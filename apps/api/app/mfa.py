"""Time-based one-time codes (RFC 6238, SHA-1, 6 digits, 30 seconds) and recovery codes."""
import base64
import hashlib
import hmac
import secrets
import struct
from time import time as clock

from cryptography.fernet import Fernet
from fastapi import HTTPException
from sqlalchemy.orm import Session

from .config import settings
from .models import RecoveryCode, User
from .security import token_hash


def cipher() -> Fernet:
    if len(settings.secret_key) < 32:
        raise HTTPException(503, "Two-step login is not configured on this server (SECRET_KEY)")
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(settings.secret_key.encode()).digest()))


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode()


def code_at(secret: str, step: int) -> str:
    digest = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{number % 1_000_000:06d}"


def use_totp(user: User, code: str) -> bool:
    """Accept the previous, current or next step, each step only once. Caller locks the user row."""
    secret = cipher().decrypt(user.totp_secret.encode()).decode()
    current = int(clock()) // 30
    for step in (current - 1, current, current + 1):
        if step > user.totp_last_step and hmac.compare_digest(code_at(secret, step).encode(), code.encode()):
            user.totp_last_step = step
            return True
    return False


def use_second_factor(db: Session, user: User, code: str) -> bool:
    code = code.replace(" ", "").replace("-", "").lower()
    if len(code) == 6:
        return use_totp(user, code)
    recovery = db.get(RecoveryCode, token_hash(code), with_for_update=True)
    if recovery and recovery.user_id == user.id:
        db.delete(recovery)
        return True
    return False


def new_recovery_codes(db: Session, user: User) -> list[str]:
    codes = [secrets.token_hex(10) for _ in range(8)]
    db.add_all(RecoveryCode(code_hash=token_hash(c), user_id=user.id) for c in codes)
    return codes
