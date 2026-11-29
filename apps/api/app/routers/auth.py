import secrets
from datetime import timedelta
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Cookie, Depends, Header, HTTPException, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import mail, mfa
from ..config import settings
from ..db import get_db
from ..models import AuditLog, EmailToken, IdentityCheck, LoginCode, RecoveryCode, User, UserSession, now
from ..security import (COOKIE, DUMMY_HASH, current_user, hasher, start_session, throttle,
                        token_hash, verify)

router = APIRouter(prefix="/auth", tags=["auth"])
Password = Field(min_length=10, max_length=128)


class Credentials(BaseModel):
    email: EmailStr
    password: str = Password


class Login(Credentials):
    code: str = Field(default="", max_length=40)


def audit(db: Session, user: User | None, action: str):
    db.add(AuditLog(user_id=user.id if user else None, action=action))


def locked(db: Session, user_id: UUID) -> User:
    return db.get(User, user_id, with_for_update=True, populate_existing=True)


def check_password(db: Session, user: User, password: str) -> User:
    """Re-authenticate before a sensitive change; returns the locked user row."""
    throttle(f"confirm:{user.id}")
    user = locked(db, user.id)
    if not verify(user.password_hash, password):
        raise HTTPException(403, "Wrong password")
    return user


def code_failed(db: Session, tasks: BackgroundTasks, user: User):
    """Every 5th wrong code in a row locks the second step: 15 minutes, doubling, at most a day.
    Only reachable with the right password, and stored so a restart does not reset it."""
    user.code_failures += 1
    audit(db, user, "login_failed_code")
    if user.code_failures % 5 == 0:
        minutes = min(15 * 2 ** min(user.code_failures // 5 - 1, 7), 1440)
        user.code_locked_until = now() + timedelta(minutes=minutes)
        if mail.configured():
            tasks.add_task(mail.send, user.email, "Market Edge: wrong two-step codes",
                           "Someone entered your password and then several wrong two-step codes. "
                           "If this was not you, change your password.")


def end_sessions(db: Session, user: User, keep: str | None = None):
    stmt = delete(UserSession).where(UserSession.user_id == user.id)
    if keep:
        stmt = stmt.where(UserSession.token_hash != token_hash(keep))
    db.execute(stmt)


def drop_tokens(db: Session, user: User, purpose: str):
    db.execute(delete(EmailToken).where(EmailToken.user_id == user.id, EmailToken.purpose == purpose))


def email_link(db: Session, tasks: BackgroundTasks, user: User, purpose: str):
    locked(db, user.id)  # serialises concurrent requests, so only one link stays live
    token = secrets.token_urlsafe(32)
    drop_tokens(db, user, purpose)
    life = timedelta(hours=24) if purpose == "verify" else timedelta(minutes=30)
    db.add(EmailToken(token_hash=token_hash(token), user_id=user.id, purpose=purpose, expires_at=now() + life))
    # The token goes after "#", so it is not sent to servers or written to access logs.
    link = f"{settings.web_url.rstrip('/')}/{purpose}#{token}"
    subject = "Confirm your email" if purpose == "verify" else "Reset your password"
    tasks.add_task(mail.send, user.email, f"Market Edge: {subject}",
                   f"{subject}:\n\n{link}\n\nIf you did not ask for this, ignore this email.")


def email_codes_on() -> bool:
    return settings.login_email_code and mail.configured()


def send_login_code(db: Session, tasks: BackgroundTasks, user: User):
    """Email a 6-digit code, at most once a minute. Caller holds the user row lock."""
    found = db.get(LoginCode, user.id)
    if found and found.sent_at > now() - timedelta(seconds=60) and found.expires_at > now():
        return
    throttle(f"code:{user.email}", limit=5, window=900)
    code = f"{secrets.randbelow(1_000_000):06d}"
    if not found:
        found = LoginCode(user_id=user.id)
        db.add(found)
    found.code_hash, found.attempts = token_hash(f"{user.id}:{code}"), 0
    found.sent_at, found.expires_at = now(), now() + timedelta(minutes=10)
    tasks.add_task(mail.send, user.email, "Market Edge: your sign-in code",
                   f"Your code is {code}. It lasts 10 minutes.\n\nNever share it. Market Edge will not ask "
                   "for it by phone or chat. If you did not try to sign in, ignore this email.")


def use_login_code(db: Session, user: User, code: str) -> bool:
    found = db.get(LoginCode, user.id)
    if not found or found.expires_at <= now() or found.attempts >= 5:
        return False
    if secrets.compare_digest(found.code_hash, token_hash(f"{user.id}:{code.strip()}")):
        db.delete(found)
        return True
    found.attempts += 1
    return False


def require_mail():
    if not mail.configured():
        raise HTTPException(503, "Email is not configured on this server")


def clear_two_step(db: Session, user: User):
    user.totp_enabled, user.totp_secret, user.totp_last_step = False, None, 0
    user.code_failures, user.code_locked_until = 0, None
    db.execute(delete(RecoveryCode).where(RecoveryCode.user_id == user.id))


def redeem(db: Session, token: str, purpose: str) -> User:
    invalid = HTTPException(400, "This link is invalid or has expired")
    seen = db.get(EmailToken, token_hash(token))
    if not seen:
        raise invalid
    user = locked(db, seen.user_id)  # user first, then token: same order everywhere
    found = db.get(EmailToken, token_hash(token), with_for_update=True, populate_existing=True)
    if not found or found.purpose != purpose or found.expires_at <= now():
        raise invalid
    db.delete(found)
    return user


@router.post("/register", status_code=201)
def register(body: Credentials, response: Response, tasks: BackgroundTasks,
             user_agent: str = Header(default=""), db: Session = Depends(get_db)):
    user = User(email=body.email.lower(), password_hash=hasher.hash(body.password))
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        raise HTTPException(409, "That email is already registered")
    audit(db, user, "register")
    if email_codes_on():
        # No session until the emailed code proves the address.
        send_login_code(db, tasks, user)
        db.commit()
        return {"email": user.email, "needs_code": True}
    if mail.configured():
        email_link(db, tasks, user, "verify")
    start_session(db, response, user, user_agent)
    db.commit()
    return {"email": user.email}


@router.post("/login")
def login(body: Login, response: Response, tasks: BackgroundTasks, user_agent: str = Header(default=""),
          db: Session = Depends(get_db)):
    email = body.email.lower()
    throttle(email)
    user = db.scalars(select(User).where(User.email == email)).first()
    checked = user.password_hash if user else DUMMY_HASH
    ok = verify(checked, body.password)  # slow on purpose, so done before locking the row
    if user and ok:
        user = locked(db, user.id)
        ok = user.password_hash == checked  # not changed while we were hashing
    if not (user and ok):
        audit(db, user, "login_failed")
        db.commit()
        raise HTTPException(401, "Wrong email or password")
    by_email = not user.totp_enabled and email_codes_on()
    if user.totp_enabled or by_email:
        if user.code_locked_until and user.code_locked_until > now():
            raise HTTPException(429, "Too many wrong two-step codes. Try again later.")
        if not body.code:
            if by_email:
                send_login_code(db, tasks, user)
                db.commit()
                return JSONResponse({"detail": "Enter the code we emailed you"}, 401, background=tasks)
            raise HTTPException(401, "Enter your two-step code")
        passed = (use_login_code(db, user, body.code) if by_email
                  else mfa.use_second_factor(db, user, body.code))
        if not passed:
            code_failed(db, tasks, user)
            db.commit()
            # returned, not raised: a raised error would drop the background email
            detail = "Wrong or expired code" if by_email else "Wrong or already used two-step code"
            return JSONResponse({"detail": detail}, 401, background=tasks)
        user.code_failures, user.code_locked_until = 0, None
        if by_email:
            user.email_verified_at = user.email_verified_at or now()
    audit(db, user, "login")
    start_session(db, response, user, user_agent)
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
    return {"email": user.email, "email_verified": user.email_verified_at is not None,
            "two_step": user.totp_enabled, "email_configured": mail.configured(),
            "email_codes": email_codes_on(), "is_admin": user.is_admin, "identity_enabled": settings.kyc_enabled,
            "two_step_available": len(settings.secret_key) >= 32}


# --- email verification and password reset ---

@router.post("/verification", status_code=202)
def send_verification(tasks: BackgroundTasks, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_mail()
    throttle(f"mail:{user.email}", limit=3, window=900)
    if user.email_verified_at is None:
        email_link(db, tasks, user, "verify")
        db.commit()
    return {"sent": True}


class Token(BaseModel):
    token: str = Field(min_length=10, max_length=100)


@router.post("/verify")
def verify_email(body: Token, signed_in: User = Depends(current_user), db: Session = Depends(get_db)):
    # Needs the account's own session, so the owner of an address cannot be tricked
    # into confirming an account that someone else created with it.
    user = redeem(db, body.token, "verify")
    if user.id != signed_in.id:
        raise HTTPException(400, "This link is invalid or has expired")
    user.email_verified_at = now()
    audit(db, user, "email_verified")
    db.commit()
    return {"verified": True}


class Forgot(BaseModel):
    email: EmailStr


@router.post("/forgot-password", status_code=202)
def forgot(body: Forgot, tasks: BackgroundTasks, db: Session = Depends(get_db)):
    require_mail()
    email = body.email.lower()
    try:
        throttle(f"reset:{email}", limit=3, window=900)
    except HTTPException:
        return {"sent": True}  # links already sent; answer the same
    if user := db.scalars(select(User).where(User.email == email)).first():
        email_link(db, tasks, user, "reset")
        audit(db, user, "reset_requested")
        db.commit()
    return {"sent": True}  # same answer whether or not the account exists


class Reset(Token):
    password: str = Password


@router.post("/reset-password")
def reset(body: Reset, db: Session = Depends(get_db)):
    """Changes the password only. Two-step login, if on, is still required to sign in."""
    user = redeem(db, body.token, "reset")
    user.password_hash = hasher.hash(body.password)
    if user.email_verified_at is None:
        # The address was never proven before now, so someone else may have created
        # this account. Remove any two-step login they set up.
        clear_two_step(db, user)
        db.execute(delete(IdentityCheck).where(IdentityCheck.user_id == user.id))
        user.is_admin = False
        user.email_verified_at = now()
    drop_tokens(db, user, "reset")
    db.execute(delete(LoginCode).where(LoginCode.user_id == user.id))
    end_sessions(db, user)
    audit(db, user, "password_reset")
    db.commit()
    return {"reset": True}


class ChangePassword(BaseModel):
    password: str = Password
    new_password: str = Password


@router.post("/change-password", status_code=204)
def change_password(body: ChangePassword, me_session: str | None = Cookie(default=None),
                    user: User = Depends(current_user), db: Session = Depends(get_db)):
    user = check_password(db, user, body.password)
    user.password_hash = hasher.hash(body.new_password)
    end_sessions(db, user, keep=me_session)
    drop_tokens(db, user, "reset")
    audit(db, user, "password_changed")
    db.commit()


# --- two-step login ---

class Confirm(BaseModel):
    password: str = Password


class ConfirmCode(Confirm):
    code: str = Field(min_length=6, max_length=40)


@router.post("/two-step/setup")
def two_step_setup(body: Confirm, user: User = Depends(current_user), db: Session = Depends(get_db)):
    cipher = mfa.cipher()
    user = check_password(db, user, body.password)
    if mail.configured() and user.email_verified_at is None:
        raise HTTPException(409, "Confirm your email before turning on two-step login")
    if user.totp_enabled:
        raise HTTPException(409, "Two-step login is already on")
    secret = mfa.new_secret()
    user.totp_secret = cipher.encrypt(secret.encode()).decode()
    db.commit()
    uri = f"otpauth://totp/Market%20Edge:{quote(user.email)}?secret={secret}&issuer=Market%20Edge"
    return {"secret": secret, "uri": uri}


@router.post("/two-step/enable")
def two_step_enable(body: ConfirmCode, me_session: str | None = Cookie(default=None),
                    user: User = Depends(current_user), db: Session = Depends(get_db)):
    user = check_password(db, user, body.password)
    if user.totp_enabled or not user.totp_secret:
        raise HTTPException(409, "Start setup first")
    if not mfa.use_totp(user, body.code.replace(" ", "")):
        raise HTTPException(403, "Wrong code")
    user.totp_enabled = True
    codes = mfa.new_recovery_codes(db, user)
    end_sessions(db, user, keep=me_session)
    audit(db, user, "two_step_on")
    db.commit()
    return {"recovery_codes": codes}  # shown once


@router.post("/two-step/disable", status_code=204)
def two_step_disable(body: ConfirmCode, user: User = Depends(current_user), db: Session = Depends(get_db)):
    user = check_password(db, user, body.password)
    if not user.totp_enabled or not mfa.use_second_factor(db, user, body.code):
        raise HTTPException(403, "Wrong code")
    clear_two_step(db, user)
    audit(db, user, "two_step_off")
    db.commit()


# --- signed-in devices ---

@router.get("/sessions")
def sessions(me_session: str | None = Cookie(default=None), user: User = Depends(current_user),
             db: Session = Depends(get_db)):
    rows = db.scalars(select(UserSession).where(UserSession.user_id == user.id, UserSession.expires_at > now())
                      .order_by(UserSession.created_at.desc()))
    return [{"id": s.id, "user_agent": s.user_agent, "created_at": s.created_at,
             "current": s.token_hash == token_hash(me_session)} for s in rows]


@router.delete("/sessions/{session_id}", status_code=204)
def end_session(session_id: UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    session = db.scalars(select(UserSession).where(UserSession.id == session_id,
                                                   UserSession.user_id == user.id)).first()
    if not session:
        raise HTTPException(404, "Session not found")
    db.delete(session)
    audit(db, user, "session_ended")
    db.commit()
