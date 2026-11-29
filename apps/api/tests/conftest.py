import os

os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://me:me@localhost:5432/marketedge_test")
os.environ["COOKIE_SECURE"] = "false"
os.environ["SECRET_KEY"] = "test-only-secret-key-0123456789abcdef"
os.environ["SMTP_HOST"] = ""
os.environ["ANTHROPIC_API_KEY"] = ""
os.environ["LOGIN_EMAIL_CODE"] = "false"
os.environ["KYC_ENABLED"] = "false"

import uuid

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.main import app
from app.seed import seed

HEADERS = {"X-Requested-With": "market-edge"}


@pytest.fixture(scope="session", autouse=True)
def database():
    root = os.path.dirname(os.path.dirname(__file__))
    config = Config(os.path.join(root, "alembic.ini"))
    config.set_main_option("script_location", os.path.join(root, "migrations"))
    command.upgrade(config, "head")
    seed()


def new_client():
    client = TestClient(app, headers=HEADERS)
    response = client.post("/api/v1/auth/register",
                           json={"email": f"{uuid.uuid4().hex}@example.com", "password": "correct horse battery"})
    assert response.status_code == 201, response.text
    return client


@pytest.fixture
def client():
    return new_client()


@pytest.fixture
def trader(client):
    return Trader(client)


class Trader:
    def __init__(self, client, commission="0", slippage="0", funds="1000"):
        self.c = client
        self.account = client.post("/api/v1/paper/accounts", json={
            "name": "t", "commission_rate": commission, "slippage_rate": slippage}).json()["id"]
        self.instrument = self.find("AAPL")
        self.base = f"/api/v1/paper/accounts/{self.account}"
        if funds:
            assert client.post(f"{self.base}/funds", json={"currency": "USD", "amount": funds}).status_code == 201

    def find(self, symbol):
        return self.c.get("/api/v1/instruments", params={"q": symbol}).json()[0]["id"]

    def price(self, value, instrument=None):
        r = self.c.post("/api/v1/paper/prices", json={"instrument_id": instrument or self.instrument, "price": value})
        assert r.status_code == 201, r.text

    def order(self, side, qty, kind="market", at=None, key=None, instrument=None):
        return self.c.post(f"{self.base}/orders", json={
            "instrument_id": instrument or self.instrument, "idempotency_key": key or uuid.uuid4().hex,
            "side": side, "order_type": kind, "quantity": qty, "trigger_price": at})

    def state(self):
        return self.c.get(self.base).json()
