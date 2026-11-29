"""ID document and selfie, reviewed by a person. No automatic face matching or document checks.

Images are re-encoded (which strips location and device metadata), encrypted before they reach
the database, shown only to administrators, and deleted when a submission is rejected.
"""
import base64
import binascii
import hashlib
import io
import threading
from datetime import datetime
from uuid import UUID

from cryptography.fernet import Fernet
from fastapi import APIRouter, Depends, HTTPException, Response
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import mail
from ..config import settings
from ..db import get_db
from ..models import AuditLog, IdentityCheck, User, now
from ..security import current_user, throttle

router = APIRouter(tags=["identity verification"])
# Decoding photos is memory hungry, so only this many submissions are processed at once per process.
decoding = threading.BoundedSemaphore(2)


def cipher() -> Fernet:
    if not settings.kyc_enabled or len(settings.secret_key) < 32:
        raise HTTPException(503, "Identity verification is not enabled on this server")
    key = hashlib.sha256(b"identity:" + settings.secret_key.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def clean_image(data: str, label: str) -> bytes:
    bad = HTTPException(422, f"{label}: use a clear JPEG or PNG photo, at least 400 pixels wide")
    try:
        image = Image.open(io.BytesIO(base64.b64decode(data, validate=True)), formats=["JPEG", "PNG"])
        width, height = image.size  # read from the header, before decoding pixels
        if min(width, height) < 300 or max(width, height) < 400 or width * height > 12_500_000:
            raise bad
        image = ImageOps.exif_transpose(image).convert("RGB")
        image.thumbnail((2000, 2000))
    except (binascii.Error, UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise bad
    out = io.BytesIO()
    Image.frombytes("RGB", image.size, image.tobytes()).save(out, "JPEG", quality=88)  # no metadata
    return out.getvalue()


def audit(db: Session, user: User, action: str, detail: str = ""):
    db.add(AuditLog(user_id=user.id, action=action, detail=detail))


def own_check(db: Session, user: User) -> IdentityCheck | None:
    return db.scalars(select(IdentityCheck).where(IdentityCheck.user_id == user.id)
                      .with_for_update()).first()


@router.get("/identity")
def status(user: User = Depends(current_user), db: Session = Depends(get_db)):
    found = db.scalars(select(IdentityCheck).where(IdentityCheck.user_id == user.id)).first()
    return {"enabled": settings.kyc_enabled and len(settings.secret_key) >= 32,
            "status": found.status if found else "none", "reason": found.reason if found else ""}


class Submission(BaseModel):
    consent: bool
    id_image: str = Field(max_length=4_000_000)  # base64
    selfie_image: str = Field(max_length=4_000_000)


@router.post("/identity", status_code=201)
def submit(body: Submission, user: User = Depends(current_user), db: Session = Depends(get_db)):
    box = cipher()
    if not body.consent:
        raise HTTPException(422, "Consent is required")
    if mail.configured() and user.email_verified_at is None:
        raise HTTPException(409, "Confirm your email first")
    throttle(f"identity:{user.id}", limit=5, window=3600)
    existing = db.scalar(select(IdentityCheck.status).where(IdentityCheck.user_id == user.id))
    if existing in ("pending", "approved"):
        raise HTTPException(409, f"Your verification is already {existing}")
    db.commit()  # do not hold a database connection while decoding
    if not decoding.acquire(blocking=False):
        raise HTTPException(503, "Busy processing other uploads. Try again in a moment.")
    try:
        id_image = clean_image(body.id_image, "ID photo")
        selfie = clean_image(body.selfie_image, "Selfie")
    finally:
        decoding.release()
    db.get(User, user.id, with_for_update=True)  # one submission at a time
    found = own_check(db, user)
    if found and found.status != "rejected":
        raise HTTPException(409, f"Your verification is already {found.status}")
    if not found:
        found = IdentityCheck(user_id=user.id)
        db.add(found)
    found.status, found.reason, found.consent_at = "pending", "", now()
    found.decided_at = found.decided_by = None
    found.id_image, found.selfie_image = box.encrypt(id_image), box.encrypt(selfie)
    audit(db, user, "identity_submitted")
    db.commit()
    return {"status": "pending"}


@router.delete("/identity", status_code=204)
def withdraw(user: User = Depends(current_user), db: Session = Depends(get_db)):
    if found := own_check(db, user):
        db.delete(found)
        audit(db, user, "identity_deleted")
        db.commit()


def admin(user: User = Depends(current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(403, "Administrators only")
    # Emailed codes are not enough: whoever holds the mailbox could also reset the password.
    # Turning the authenticator on signs out every other session of the account.
    if not user.totp_enabled:
        raise HTTPException(403, "Set up an authenticator app before reviewing identity documents")
    return user


@router.get("/admin/identity")
def pending(reviewer: User = Depends(admin), db: Session = Depends(get_db)):
    rows = db.execute(select(IdentityCheck.id, User.email, IdentityCheck.consent_at)
                      .join(User, User.id == IdentityCheck.user_id)
                      .where(IdentityCheck.status == "pending", IdentityCheck.user_id != reviewer.id)
                      .order_by(IdentityCheck.consent_at).limit(100))
    return [{"id": i, "email": e, "submitted_at": at} for i, e, at in rows]


@router.get("/admin/identity/{check_id}/{kind}")
def image(check_id: UUID, kind: str, reviewer: User = Depends(admin), db: Session = Depends(get_db)):
    box = cipher()
    found = db.get(IdentityCheck, check_id)
    data = {"id": found.id_image, "selfie": found.selfie_image}.get(kind) if found else None
    if not data or found.user_id == reviewer.id:
        raise HTTPException(404, "Not found")
    audit(db, reviewer, "identity_viewed", f"{check_id} {kind}")
    db.commit()
    return Response(box.decrypt(data), media_type="image/jpeg",
                    headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


class Decision(BaseModel):
    approve: bool
    submitted_at: datetime  # which submission the reviewer looked at
    reason: str = Field(default="", max_length=200)


@router.post("/admin/identity/{check_id}")
def decide(check_id: UUID, body: Decision, reviewer: User = Depends(admin), db: Session = Depends(get_db)):
    found = db.get(IdentityCheck, check_id, with_for_update=True)
    if not found:
        raise HTTPException(404, "Not found")
    if found.user_id == reviewer.id:
        raise HTTPException(403, "You cannot review your own documents")
    if found.status != "pending":
        raise HTTPException(409, f"Already {found.status}")
    if body.submitted_at != found.consent_at:
        raise HTTPException(409, "These photos were replaced. Open the submission again.")
    if not body.approve and not body.reason.strip():
        raise HTTPException(422, "Give a reason for rejecting")
    found.status = "approved" if body.approve else "rejected"
    found.reason, found.decided_at, found.decided_by = body.reason.strip(), now(), reviewer.id
    if not body.approve:
        found.id_image = found.selfie_image = None
    audit(db, reviewer, f"identity_{found.status}", str(check_id))
    db.commit()
    return {"status": found.status}
