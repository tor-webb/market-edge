import base64
import io
import re
import uuid

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select, text

from app import mail, security
from app.config import settings
from app.db import SessionLocal, engine
from app.main import app
from app.models import IdentityCheck, User

from conftest import HEADERS, new_client

A = "/api/v1/auth"
PASSWORD = "correct horse battery"


@pytest.fixture(autouse=True)
def reset_throttle():
    security._attempts.clear()


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(settings, "smtp_host", "smtp.invalid")
    monkeypatch.setattr(settings, "smtp_from", "no-reply@example.com")
    monkeypatch.setattr(settings, "login_email_code", True)
    monkeypatch.setattr(mail, "send", lambda to, subject, body: sent.append((to, body)))
    return sent


def code_in(outbox):
    return re.search(r"\b(\d{6})\b", outbox[-1][1]).group(1)


def start(outbox):
    c = TestClient(app, headers=HEADERS)
    email = f"{uuid.uuid4().hex}@example.com"
    r = c.post(f"{A}/register", json={"email": email, "password": PASSWORD})
    assert r.json()["needs_code"] is True
    return c, {"email": email, "password": PASSWORD}


def test_signup_and_signin_need_the_emailed_code(outbox):
    c, who = start(outbox)
    assert c.get(f"{A}/me").status_code == 401  # no session before the code
    first = code_in(outbox)
    wrong = "000000" if first != "000000" else "000001"
    assert c.post(f"{A}/login", json={**who, "code": wrong}).status_code == 401
    assert c.post(f"{A}/login", json={**who, "code": first}).status_code == 200
    assert c.get(f"{A}/me").json()["email_verified"] is True
    assert c.post(f"{A}/login", json={**who, "code": first}).status_code == 401  # single use
    assert c.post(f"{A}/login", json=who).json()["detail"] == "Enter the code we emailed you"
    assert code_in(outbox) != first and len(outbox) == 2
    c.post(f"{A}/login", json=who)
    assert len(outbox) == 2  # not resent within a minute


def test_code_dies_after_five_wrong_tries(outbox):
    c, who = start(outbox)
    good = code_in(outbox)
    for n in range(5):
        security._attempts.clear()
        c.post(f"{A}/login", json={**who, "code": "abc"})
    assert c.post(f"{A}/login", json={**who, "code": good}).status_code == 429


def test_expired_code(outbox, monkeypatch):
    from datetime import timedelta

    from app.routers import auth
    c, who = start(outbox)
    real = auth.now
    monkeypatch.setattr(auth, "now", lambda: real() + timedelta(minutes=11))
    assert c.post(f"{A}/login", json={**who, "code": code_in(outbox)}).status_code == 401


def photo(size=(900, 600), fmt="JPEG"):
    out = io.BytesIO()
    image = Image.new("RGB", size, (30, 90, 160))
    exif = Image.Exif()
    exif[0x010F] = "SecretCameraMaker"
    image.save(out, fmt, **({"exif": exif} if fmt == "JPEG" else {}))
    return base64.b64encode(out.getvalue()).decode()


def submission(**kw):
    return {"consent": True, "id_image": photo(), "selfie_image": photo((600, 800)), **kw}


@pytest.fixture
def kyc(monkeypatch):
    monkeypatch.setattr(settings, "kyc_enabled", True)


def reviewer(monkeypatch):
    c = new_client()
    email = c.get(f"{A}/me").json()["email"]
    with SessionLocal() as db:
        user = db.scalars(select(User).where(User.email == email)).one()
        user.is_admin = True
        user.totp_enabled = True
        db.commit()
    return c


def pending_row(admin, owner):
    email = owner.get(f"{A}/me").json()["email"]
    return next(x for x in admin.get("/api/v1/admin/identity").json() if x["email"] == email)


def test_identity_is_off_by_default(client):
    assert client.get("/api/v1/identity").json()["enabled"] is False
    assert client.post("/api/v1/identity", json=submission()).status_code == 503


@pytest.mark.parametrize("change", [
    {"consent": False}, {"id_image": "not-base64!!"}, {"id_image": base64.b64encode(b"<svg/>").decode()},
    {"selfie_image": photo((100, 100))}])
def test_bad_submissions(client, kyc, change):
    assert client.post("/api/v1/identity", json=submission(**change)).status_code == 422


def test_review_flow_privacy_and_encryption(client, kyc, monkeypatch):
    assert client.post("/api/v1/identity", json=submission()).status_code == 201
    assert client.post("/api/v1/identity", json=submission()).status_code == 409
    admin = reviewer(monkeypatch)
    first = pending_row(admin, client)
    check = first["id"]
    with SessionLocal() as db:
        stored = db.get(IdentityCheck, uuid.UUID(check)).id_image
    assert not stored.startswith(b"\xff\xd8")  # not a readable JPEG
    assert client.get(f"/api/v1/admin/identity/{check}/id").status_code == 403  # owner is not an admin
    assert new_client().get(f"/api/v1/admin/identity/{check}/id").status_code == 403
    seen = admin.get(f"/api/v1/admin/identity/{check}/id")
    assert seen.status_code == 200 and seen.headers["cache-control"] == "no-store"
    assert seen.content.startswith(b"\xff\xd8") and b"SecretCameraMaker" not in seen.content
    url = f"/api/v1/admin/identity/{check}"
    seen_at = {"submitted_at": first["submitted_at"]}
    assert admin.post(url, json={"approve": False, **seen_at}).status_code == 422
    assert admin.post(url, json={"approve": False, "reason": "Blurry", **seen_at}).json() == {"status": "rejected"}
    assert admin.get(f"{url}/id").status_code == 404  # images deleted
    assert client.get("/api/v1/identity").json()["reason"] == "Blurry"
    assert client.post("/api/v1/identity", json=submission()).status_code == 201
    assert admin.post(url, json={"approve": True, **seen_at}).status_code == 409  # photos were replaced
    seen_at = {"submitted_at": pending_row(admin, client)["submitted_at"]}
    assert admin.post(url, json={"approve": True, **seen_at}).json() == {"status": "approved"}
    assert client.delete("/api/v1/identity").status_code == 204
    assert client.get("/api/v1/identity").json()["status"] == "none"


def test_admin_needs_two_step_and_cannot_self_review(kyc, monkeypatch):
    admin = reviewer(monkeypatch)
    admin.post("/api/v1/identity", json=submission())
    assert admin.get("/api/v1/admin/identity").status_code == 200
    with SessionLocal() as db:
        mine = db.scalars(select(IdentityCheck).join(User, User.id == IdentityCheck.user_id)
                          .where(User.email == admin.get(f"{A}/me").json()["email"])).one().id
    assert admin.post(f"/api/v1/admin/identity/{mine}", json={"approve": True, "submitted_at": "2026-01-01T00:00:00Z"}).status_code == 403
    with SessionLocal() as db:
        user = db.get(User, db.get(IdentityCheck, mine).user_id)
        user.totp_enabled = False
        db.commit()
    assert admin.get("/api/v1/admin/identity").status_code == 403


def test_oversized_request(client):
    assert client.post("/api/v1/identity", content=b"x" * 9_100_000).status_code == 413


def test_every_table_has_row_level_security():
    with engine.connect() as c:
        open_tables = c.execute(text(
            "select relname from pg_class where relkind = 'r' and relnamespace = 'public'::regnamespace "
            "and not relrowsecurity")).scalars().all()
    assert open_tables == []


def test_simulated_overview(client):
    items = client.get("/api/v1/simulated").json()["items"]
    assert len(items) >= 10 and all(len(i["spark"]) == 25 for i in items)


def test_email_codes_alone_do_not_open_identity_documents(kyc, outbox, monkeypatch):
    monkeypatch.setattr(settings, "login_email_code", False)
    admin = reviewer(monkeypatch)
    monkeypatch.setattr(settings, "login_email_code", True)
    with SessionLocal() as db:
        user = db.scalars(select(User).where(User.email == admin.get(f"{A}/me").json()["email"])).one()
        user.totp_enabled = False
        db.commit()
    assert admin.get("/api/v1/admin/identity").status_code == 403


def test_reset_of_unproven_account_drops_documents_and_admin(client, kyc, monkeypatch):
    client.post("/api/v1/identity", json=submission())
    email = client.get(f"{A}/me").json()["email"]
    with SessionLocal() as db:
        db.scalars(select(User).where(User.email == email)).one().is_admin = True
        db.commit()
    sent = []
    monkeypatch.setattr(settings, "smtp_host", "smtp.invalid")
    monkeypatch.setattr(settings, "smtp_from", "no-reply@example.com")
    monkeypatch.setattr(mail, "send", lambda to, subject, body: sent.append(body))
    anonymous = TestClient(app, headers=HEADERS)
    anonymous.post(f"{A}/forgot-password", json={"email": email})
    token = re.search(r"#(\S+)", sent[-1]).group(1)
    anonymous.post(f"{A}/reset-password", json={"token": token, "password": "another long password"})
    with SessionLocal() as db:
        user = db.scalars(select(User).where(User.email == email)).one()
        assert not user.is_admin
        assert db.scalars(select(IdentityCheck).where(IdentityCheck.user_id == user.id)).first() is None


def test_uploads_are_refused_when_busy(client, kyc):
    from app.routers import identity
    assert identity.decoding.acquire(blocking=False) and identity.decoding.acquire(blocking=False)
    try:
        assert client.post("/api/v1/identity", json=submission()).status_code == 503
    finally:
        identity.decoding.release()
        identity.decoding.release()


def test_chunked_bodies_are_refused(client):
    headers = {"Content-Length": "5", "Transfer-Encoding": "chunked"}
    assert client.post(f"{A}/login", content=b"hello", headers=headers).status_code == 411
