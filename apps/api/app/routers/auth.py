from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import AuditLog, User, UserSession
from ..security import (COOKIE, DUMMY_HASH, current_user, hasher, start_session, throttle,
                        token_hash, verify)

router = APIRouter(prefix="/auth", tags=["auth"])


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)


@router.post("/register", status_code=201)
def register(body: Credentials, response: Response, db: Session = Depends(get_db)):
    user = User(email=body.email.lower(), password_hash=hasher.hash(body.password))
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        raise HTTPException(409, "That email is already registered")
    db.add(AuditLog(user_id=user.id, action="register"))
    start_session(db, response, user)
    db.commit()
    return {"email": user.email}


@router.post("/login")
def login(body: Credentials, response: Response, db: Session = Depends(get_db)):
    email = body.email.lower()
    throttle(email)
    user = db.scalars(select(User).where(User.email == email)).first()
    ok = verify(user.password_hash if user else DUMMY_HASH, body.password)
    db.add(AuditLog(user_id=user.id if user else None, action="login" if ok and user else "login_failed"))
    if not (user and ok):
        db.commit()
        raise HTTPException(401, "Wrong email or password")
    start_session(db, response, user)
    db.commit()
    return {"email": user.email}


@router.post("/logout", status_code=204)
def logout(response: Response, me_session: str | None = Cookie(default=None), db: Session = Depends(get_db)):
    if me_session and (session := db.get(UserSession, token_hash(me_session))):
        db.delete(session)
        db.commit()
    response.delete_cookie(COOKIE)


@router.get("/me")
def me(user: User = Depends(current_user)):
    return {"email": user.email}
