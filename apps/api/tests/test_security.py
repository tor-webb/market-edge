import re
import time
import uuid

import pytest
from fastapi.testclient import TestClient

from app import mail, mfa, security
from app.config import settings
from app.main import app

from conftest import HEADERS

A = "/api/v1/auth"
PASSWORD = "correct horse battery"
NEW = "another long password"


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(settings, "smtp_host", "smtp.invalid")
    monkeypatch.setattr(settings, "smtp_from", "no-reply@example.com")
    monkeypatch.setattr(mail, "send", lambda to, subject, body: sent.append((to, body)))
    return sent


@pytest.fixture(autouse=True)
def reset_throttle():
    security._attempts.clear()


def anon():
    return TestClient(app, headers=HEADERS)


def link_token(outbox):
    return re.search(r"#(\S+)", outbox[-1][1]).group(1)


def email_of(client):
    return client.get(f"{A}/me").json()["email"]


def sign_in(email, password=PASSWORD, code=""):
    c = anon()
    return c, c.post(f"{A}/login", json={"email": email, "password": password, "code": code})


def test_totp_matches_rfc_6238_vectors():
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"  # ASCII 12345678901234567890
    assert mfa.code_at(secret, 59 // 30) == "287082"
    assert mfa.code_at(secret, 1111111109 // 30) == "081804"
    assert mfa.code_at(secret, 2000000000 // 30) == "279037"


def test_email_not_configured_is_reported(client):
    assert client.get(f"{A}/me").json()["email_configured"] is False
    assert client.post(f"{A}/verification").status_code == 503
    assert anon().post(f"{A}/forgot-password", json={"email": "a@example.com"}).status_code == 503


def test_verify_email_link_works_once(outbox):
    c = anon()
    email = f"{uuid.uuid4().hex}@example.com"
    c.post(f"{A}/register", json={"email": email, "password": PASSWORD})
    token = link_token(outbox)
    assert anon().post(f"{A}/reset-password", json={"token": token, "password": NEW}).status_code == 400
    assert anon().post(f"{A}/verify", json={"token": token}).status_code == 401  # needs own session
    from conftest import new_client
    assert new_client().post(f"{A}/verify", json={"token": token}).status_code == 400
    assert c.post(f"{A}/verify", json={"token": token}).status_code == 200
    assert c.post(f"{A}/verify", json={"token": token}).status_code == 400
    assert c.get(f"{A}/me").json()["email_verified"] is True


def test_password_reset(client, outbox):
    email = email_of(client)
    assert anon().post(f"{A}/forgot-password", json={"email": "nobody@example.com"}).json() == {"sent": True}
    assert outbox == []
    anon().post(f"{A}/forgot-password", json={"email": email})
    first = link_token(outbox)
    anon().post(f"{A}/forgot-password", json={"email": email})
    second = link_token(outbox)
    assert anon().post(f"{A}/reset-password", json={"token": first, "password": NEW}).status_code == 400
    assert anon().post(f"{A}/reset-password", json={"token": second, "password": NEW}).status_code == 200
    assert client.get(f"{A}/me").status_code == 401  # every device signed out
    assert sign_in(email)[1].status_code == 401
    assert sign_in(email, NEW)[1].status_code == 200


def test_expired_link(client, outbox, monkeypatch):
    from datetime import timedelta

    from app.routers import auth
    anon().post(f"{A}/forgot-password", json={"email": email_of(client)})
    real = auth.now
    monkeypatch.setattr(auth, "now", lambda: real() + timedelta(minutes=31))
    assert anon().post(f"{A}/reset-password", json={"token": link_token(outbox), "password": NEW}).status_code == 400


def test_sessions_and_password_change(client):
    email = email_of(client)
    other, _ = sign_in(email)
    listed = client.get(f"{A}/sessions").json()
    assert len(listed) == 2 and sum(s["current"] for s in listed) == 1
    theirs = next(s["id"] for s in listed if not s["current"])
    from conftest import new_client
    assert new_client().delete(f"{A}/sessions/{theirs}").status_code == 404
    assert client.delete(f"{A}/sessions/{theirs}").status_code == 204
    assert other.get(f"{A}/me").status_code == 401
    third, _ = sign_in(email)
    assert client.post(f"{A}/change-password", json={"password": "wrong password!", "new_password": NEW}).status_code == 403
    assert client.post(f"{A}/change-password", json={"password": PASSWORD, "new_password": NEW}).status_code == 204
    assert third.get(f"{A}/me").status_code == 401 and client.get(f"{A}/me").status_code == 200


def enable_two_step(client, monkeypatch):
    clock = [1_800_000_000.0]
    monkeypatch.setattr(mfa, "clock", lambda: clock[0])
    setup = client.post(f"{A}/two-step/setup", json={"password": PASSWORD})
    assert setup.status_code == 200, setup.text
    secret = setup.json()["secret"]

    def code():
        clock[0] += 30
        return mfa.code_at(secret, int(clock[0]) // 30)

    result = client.post(f"{A}/two-step/enable", json={"password": PASSWORD, "code": code()})
    assert result.status_code == 200, result.text
    return code, result.json()["recovery_codes"], clock, secret


def test_two_step_login(client, monkeypatch):
    email = email_of(client)
    code, recovery, clock, secret = enable_two_step(client, monkeypatch)
    assert sign_in(email)[1].json()["detail"] == "Enter your two-step code"
    assert sign_in(email, code="abcdef")[1].status_code == 401
    good = code()
    assert sign_in(email, code=good)[1].status_code == 200
    assert sign_in(email, code=good)[1].status_code == 401  # no replay
    assert sign_in(email, code=recovery[0])[1].status_code == 200
    assert sign_in(email, code=recovery[0])[1].status_code == 401  # single use
    # wrong password never reveals that a second step exists
    assert sign_in(email, "wrong password!")[1].json()["detail"] == "Wrong email or password"
    assert client.post(f"{A}/two-step/disable", json={"password": PASSWORD, "code": recovery[1]}).status_code == 204
    assert sign_in(email)[1].status_code == 200


def test_password_reset_keeps_two_step(client, outbox, monkeypatch):
    email = email_of(client)
    client.post(f"{A}/verification")
    assert client.post(f"{A}/verify", json={"token": link_token(outbox)}).status_code == 200
    enable_two_step(client, monkeypatch)
    anon().post(f"{A}/forgot-password", json={"email": email})
    anon().post(f"{A}/reset-password", json={"token": link_token(outbox), "password": NEW})
    assert sign_in(email, NEW)[1].json()["detail"] == "Enter your two-step code"


def test_two_step_unavailable_without_key(client, monkeypatch):
    monkeypatch.setattr(settings, "secret_key", "")
    assert client.post(f"{A}/two-step/setup", json={"password": PASSWORD}).status_code == 503


def test_login_is_throttled(client):
    email = email_of(client)
    statuses = [sign_in(email, "wrong password!")[1].status_code for _ in range(10)]
    assert statuses[-1] == 429


def test_reset_reclaims_an_account_someone_else_created(client, outbox, monkeypatch):
    email = email_of(client)  # never confirmed: could be a squatter
    monkeypatch.setattr(settings, "smtp_host", "")
    enable_two_step(client, monkeypatch)
    monkeypatch.setattr(settings, "smtp_host", "smtp.invalid")
    anon().post(f"{A}/forgot-password", json={"email": email})
    anon().post(f"{A}/reset-password", json={"token": link_token(outbox), "password": NEW})
    assert sign_in(email, NEW)[1].status_code == 200


def test_two_step_needs_confirmed_email_when_mail_works(client, outbox):
    assert client.post(f"{A}/two-step/setup", json={"password": PASSWORD}).status_code == 409


def test_wrong_codes_lock_the_second_step(client, outbox, monkeypatch):
    email = email_of(client)
    monkeypatch.setattr(settings, "smtp_host", "")
    code, *_ = enable_two_step(client, monkeypatch)
    monkeypatch.setattr(settings, "smtp_host", "smtp.invalid")
    outbox.clear()
    for _ in range(5):
        assert sign_in(email, code="abcdef")[1].status_code == 401
    assert len(outbox) == 1  # owner is told
    security._attempts.clear()  # as after a restart
    assert sign_in(email, code=code())[1].status_code == 429


def test_concurrent_reset_requests_leave_one_link(client, outbox):
    from concurrent.futures import ThreadPoolExecutor

    email = email_of(client)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(lambda _: anon().post(f"{A}/forgot-password", json={"email": email}), range(3)))
    tokens = [re.search(r"#(\S+)", body).group(1) for _, body in outbox]
    results = [anon().post(f"{A}/reset-password", json={"token": t, "password": NEW}).status_code for t in tokens]
    assert sorted(results) == [200, 400, 400]
    assert anon().post(f"{A}/forgot-password", json={"email": email}).status_code == 202  # silent when throttled
