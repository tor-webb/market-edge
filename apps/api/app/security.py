import hashlib
import secrets
import time
from collections import defaultdict
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error
from fastapi import Cookie, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import User, UserSession, now

hasher = PasswordHasher()
DUMMY_HASH = hasher.hash("not-a-real-password")
COOKIE = "me_session"
_attempts: dict[str, list[float]] = defaultdict(list)  # per process; use Redis when scaled out


def throttle(key: str, limit: int = 8, window: int = 300):
    if len(_attempts) > 10_000:  # drop keys idle for longer than the longest window
        for stale in [k for k, times in _attempts.items() if times[-1] < time.monotonic() - 900]:
            del _attempts[stale]
    recent = [t for t in _attempts[key] if t > time.monotonic() - window]
    if len(recent) >= limit:
        raise HTTPException(429, "Too many attempts. Try again in a few minutes.")
    _attempts[key] = recent + [time.monotonic()]


def verify(password_hash: str, password: str) -> bool:
    try:
        return hasher.verify(password_hash, password)
    except Argon2Error:
        return False


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(db: Session, response: Response, user: User, user_agent: str = ""):
    token = secrets.token_urlsafe(32)
    db.add(UserSession(token_hash=token_hash(token), user_id=user.id,
                       expires_at=now() + timedelta(hours=settings.session_hours),
                       user_agent=user_agent[:200]))
    response.set_cookie(COOKIE, token, httponly=True, secure=settings.cookie_secure,
                        samesite="lax", max_age=settings.session_hours * 3600)


def current_user(me_session: str | None = Cookie(default=None), db: Session = Depends(get_db)) -> User:
    if me_session:
        session = db.get(UserSession, token_hash(me_session))
        if session and session.expires_at > now():
            return db.get(User, session.user_id)
    raise HTTPException(401, "Sign in required")
