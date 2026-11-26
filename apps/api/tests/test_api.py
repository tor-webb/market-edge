from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.config import settings
from app.db import engine
from app.main import app

from conftest import HEADERS, Trader, new_client


def D(value):
    return Decimal(value)


def test_auth_required_and_csrf_header():
    anonymous = TestClient(app, headers=HEADERS)
    assert anonymous.get("/api/v1/watchlist").status_code == 401
    assert TestClient(app).post("/api/v1/auth/logout").status_code == 403


def test_login_logout(client):
    email = client.get("/api/v1/auth/me").json()["email"]
    client.post("/api/v1/auth/logout")
    assert client.get("/api/v1/auth/me").status_code == 401
    bad = {"email": email, "password": "wrong password!!"}
    assert client.post("/api/v1/auth/login", json=bad).status_code == 401
    assert client.post("/api/v1/auth/login", json={**bad, "password": "correct horse battery"}).status_code == 200


def test_registry_and_watchlist(client):
    assert len(client.get("/api/v1/exchanges").json()) >= 30
    gold = client.get("/api/v1/instruments", params={"asset_class": "commodity", "q": "gold"}).json()[0]
    client.put(f"/api/v1/watchlist/{gold['id']}")
    client.put(f"/api/v1/watchlist/{gold['id']}")
    assert [i["symbol"] for i in client.get("/api/v1/watchlist").json()] == ["XAU"]
    client.delete(f"/api/v1/watchlist/{gold['id']}")
    assert client.get("/api/v1/watchlist").json() == []


def test_users_cannot_see_each_other(trader):
    mine = trader.c.post("/api/v1/instruments", json={
        "asset_class": "bond", "symbol": "MYBOND", "name": "x", "currency": "USD"}).json()
    other = new_client()
    assert other.get(trader.base).status_code == 404
    assert other.get("/api/v1/instruments", params={"q": "MYBOND"}).json() == []
    assert other.put(f"/api/v1/watchlist/{mine['id']}").status_code == 404


def test_market_order_needs_a_price(client):
    assert Trader(client).order("buy", "1").json()["status"] == "rejected"


def test_buy_sell_accounting(client):
    t = Trader(client, commission="0.01")
    t.price("100")
    assert t.order("buy", "4").json()["status"] == "filled"  # 400 + 4 fee
    t.price("150")
    assert t.order("sell", "1").json()["status"] == "filled"  # 150 - 1.5 fee, cost 100
    s = t.state()
    assert D(s["cash"][0]["total"]) == D("744.5")
    assert D(s["positions"][0]["cost"]) == D("300")
    assert D(s["positions"][0]["unrealised"]) == D("150")
    assert D(s["realised"]["USD"]) == D("50")
    assert D(s["fees"]["USD"]) == D("5.5")
    with engine.connect() as c:
        assert c.execute(text("select count(*) from (select transaction_id, currency from ledger_entries "
                              "group by 1,2 having sum(amount) <> 0) x")).scalar() == 0


def test_slippage_applies_to_market_orders(client):
    t = Trader(client, slippage="0.01")
    t.price("100")
    assert D(t.order("buy", "1").json()["fill_price"]) == D("101")


def test_no_short_selling_or_overspending(trader):
    trader.price("100")
    assert trader.order("sell", "1").json()["status"] == "rejected"
    assert trader.order("buy", "11").json()["status"] == "rejected"


def test_waiting_orders_reserve_cash_then_fill(trader):
    trader.price("100")
    assert trader.order("buy", "8", "limit", "90").json()["status"] == "open"  # reserves 720
    assert trader.order("buy", "3").json()["status"] == "rejected"
    assert D(trader.state()["cash"][0]["available"]) == D("280")
    trader.price("85")
    s = trader.state()
    assert D(s["cash"][0]["total"]) == D("320") and D(s["positions"][0]["quantity"]) == 8


def test_stop_sell_and_committed_quantity(trader):
    trader.price("100")
    trader.order("buy", "2")
    assert trader.order("sell", "2", "stop", "90").json()["status"] == "open"
    assert trader.order("sell", "1").json()["status"] == "rejected"
    trader.price("89")
    assert trader.state()["positions"] == []


def test_cancel(trader):
    order = trader.order("buy", "1", "limit", "50").json()
    assert trader.c.post(f"{trader.base}/orders/{order['id']}/cancel").json()["status"] == "cancelled"
    assert trader.c.post(f"{trader.base}/orders/{order['id']}/cancel").status_code == 409
    trader.price("40")
    assert trader.state()["positions"] == []


def test_duplicate_submission_creates_one_order(trader):
    trader.price("100")
    first = trader.order("buy", "1", key="same-key-123").json()
    assert trader.order("buy", "1", key="same-key-123").json()["id"] == first["id"]
    assert trader.order("buy", "2", key="same-key-123").status_code == 409
    assert len(trader.state()["orders"]) == 1


def test_concurrent_orders_cannot_spend_twice(trader):
    trader.price("100")
    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(lambda _: trader.order("buy", "6").json()["status"], range(6)))
    assert results.count("filled") == 1
    assert D(trader.state()["cash"][0]["total"]) == D("400")


def test_bond_priced_per_100_face(trader):
    bond = trader.c.post("/api/v1/instruments", json={
        "asset_class": "bond", "symbol": "B1", "name": "Bond", "currency": "USD"}).json()["id"]
    trader.price("98", bond)
    assert trader.order("buy", "1000", instrument=bond).json()["status"] == "filled"
    assert D(trader.state()["cash"][0]["total"]) == D("20")


def test_currencies_are_not_mixed(trader):
    scom = trader.find("SCOM")
    trader.price("20", scom)
    assert "KES" in trader.order("buy", "1", instrument=scom).json()["reason"]


def test_kill_switch(trader, monkeypatch):
    trader.price("100")
    monkeypatch.setattr(settings, "trading_suspended", True)
    assert trader.order("buy", "1").json()["status"] == "rejected"


@pytest.mark.parametrize("bad", ["0", "-1", "NaN", "1.123456789"])
def test_invalid_quantity(trader, bad):
    assert trader.order("buy", bad).status_code == 422


def test_ledger_is_immutable(trader):
    with pytest.raises(DBAPIError), engine.begin() as c:
        c.execute(text("delete from ledger_entries"))
