import uuid
from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select, text

from app import security
from app.config import settings
from app.db import SessionLocal, engine
from app.models import Stake

from conftest import new_client

API = "/api/v1"
D = Decimal


@pytest.fixture(autouse=True)
def reset_throttle():
    security._attempts.clear()


def person():
    client = new_client()
    account = client.get(f"{API}/paper/accounts").json()[0]["id"]
    return client, account


def look(client, account):
    return client.get(f"{API}/wallet/{account}").json()


def held(client, account, asset="USD", field="balance"):
    return next((D(a[field]) for a in look(client, account)["assets"] if a["asset"] == asset), D(0))


def send(client, account, to, amount, asset="USD", key=None):
    return client.post(f"{API}/wallet/{account}/transfer", json={
        "to_address": to, "asset": asset, "amount": amount, "idempotency_key": key or uuid.uuid4().hex})


def stake(client, account, amount, asset="USD", key=None):
    return client.post(f"{API}/wallet/{account}/stakes", json={
        "asset": asset, "amount": amount, "idempotency_key": key or uuid.uuid4().hex})


def balanced():
    with engine.connect() as c:
        return c.execute(text("select count(*) from (select transaction_id from ledger_entries "
                              "group by 1, currency having sum(amount) <> 0) x")).scalar() == 0


def test_demo_starts_with_ten_thousand_once():
    client, account = person()
    assert len(client.get(f"{API}/paper/accounts").json()) == 1
    assert held(client, account) == D("10000")


def test_transfer_between_wallets_and_users():
    a, first = person()
    b, other = person()
    second = a.post(f"{API}/paper/accounts", json={"name": "second"}).json()["id"]
    assert send(a, first, look(a, second)["address"], "100").status_code == 201
    address = look(b, other)["address"]
    key = "same-transfer-key"
    one = send(a, first, address, "250.5", key=key).json()
    assert send(a, first, address, "250.5", key=key).json() == one
    assert send(a, first, address, "9", key=key).status_code == 409
    assert (held(a, first), held(a, second), held(b, other)) == (D("9649.5"), D("100"), D("10250.5"))
    assert look(b, other)["transfers"][0]["direction"] == "in"
    assert balanced()


def test_transfer_guards(monkeypatch):
    a, first = person()
    b, other = person()
    address = look(b, other)["address"]
    assert send(a, first, address, "10000.01").status_code == 409
    assert send(a, first, address, "-5").status_code == 422
    assert send(a, first, look(a, first)["address"], "1").status_code == 422
    assert send(a, first, "ME-DEMO-" + uuid.uuid4().hex, "1").status_code == 404
    assert send(a, first, "nonsense", "1").status_code == 404
    assert send(b, first, address, "1").status_code == 404  # not b's wallet
    assert a.get(f"{API}/wallet/{other}").status_code == 404
    # money reserved by a waiting order cannot leave
    instrument = a.get(f"{API}/instruments", params={"q": "AAPL"}).json()[0]["id"]
    order = a.post(f"{API}/paper/accounts/{first}/orders", json={
        "instrument_id": instrument, "side": "buy", "order_type": "limit", "quantity": "90",
        "trigger_price": "1", "idempotency_key": uuid.uuid4().hex}).json()
    assert order["status"] == "open"
    assert send(a, first, address, "9950").status_code == 409
    assert stake(a, first, "9950").status_code == 409
    assert send(a, first, address, "9910").status_code == 201
    monkeypatch.setattr(settings, "trading_suspended", True)
    assert send(a, first, address, "1").status_code == 409
    assert stake(a, first, "1").status_code == 409


def test_opposite_transfers_at_once_do_not_deadlock():
    from concurrent.futures import ThreadPoolExecutor
    a, first = person()
    b, other = person()
    to_b, to_a = look(b, other)["address"], look(a, first)["address"]
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda i: send(a, first, to_b, "10") if i % 2 else send(b, other, to_a, "10"),
                                range(12)))
    assert all(r.status_code == 201 for r in results)
    assert held(a, first) == held(b, other) == D("10000")


def launch(client, account, symbol, percent="10", supply=1000000):
    return client.post(f"{API}/wallet/{account}/tokens", json={
        "symbol": symbol, "name": "My token", "supply": supply, "staking_percent": percent})


def symbol():
    return "T" + uuid.uuid4().hex[:6].upper()


def test_launch_and_move_a_token():
    a, first = person()
    b, other = person()
    mine = symbol()
    assert launch(a, first, mine).status_code == 201
    assert launch(b, other, mine).status_code == 409
    assert held(a, first, mine) == D("1000000")
    assert send(a, first, look(b, other)["address"], "5", asset=mine).status_code == 201
    assert held(b, other, mine) == D("5")
    for bad in ["USDT", "AAPL"]:
        assert launch(a, first, bad).status_code == 409
    for bad in ["USD", "abc1", "TOOLONGSYM"]:
        assert launch(a, first, bad).status_code == 422
    # tokens cannot be created through "add funds"
    assert a.post(f"{API}/paper/accounts/{first}/funds", json={"currency": mine, "amount": "1"}).status_code == 422
    for _ in range(4):
        assert launch(a, first, symbol()).status_code == 201
    assert launch(a, first, symbol()).status_code == 409
    assert balanced()


def test_staking_pays_for_time_staked_once():
    a, first = person()
    key = "same-stake-key"
    made = stake(a, first, "1000", key=key).json()
    assert stake(a, first, "1000", key=key).json() == made
    assert (held(a, first), held(a, first, field="staked")) == (D("9000"), D("1000"))
    with SessionLocal() as db:
        record = db.scalars(select(Stake).where(Stake.id == uuid.UUID(made["id"]))).one()
        record.created_at -= timedelta(days=365)
        db.commit()
    paid = D(a.post(f"{API}/wallet/{first}/stakes/{made['id']}/unstake").json()["reward"])
    assert D("50") <= paid < D("50.01")  # 5% of 1000 for a year
    assert held(a, first) == D("10000") + paid and held(a, first, field="staked") == 0
    assert a.post(f"{API}/wallet/{first}/stakes/{made['id']}/unstake").status_code == 409
    b, other = person()
    assert b.post(f"{API}/wallet/{other}/stakes/{made['id']}/unstake").status_code == 404
    flat = symbol()
    launch(a, first, flat, percent="0")
    assert stake(a, first, "1", asset=flat).status_code == 409
    assert balanced()


def test_received_token_shows_its_staking_rate():
    a, first = person()
    b, other = person()
    mine = symbol()
    launch(a, first, mine, percent="7.5")
    send(a, first, look(b, other)["address"], "10", asset=mine)
    rates = {x["asset"]: D(x["staking_rate"]) for x in look(b, other)["assets"]}
    assert rates == {mine: D("0.075"), "USD": D("0.05"), "MEDGE": D("0.08")}


def test_platform_token_and_mode():
    a, first = person()
    assert held(a, first, "MEDGE") == D("100")
    assert launch(a, first, "MEDGE").status_code == 409
    assert a.get(f"{API}/wallet/mode").json()["real_enabled"] is False
    assert any(t["platform"] for t in a.get(f"{API}/wallet/tokens").json()["tokens"])
    assert balanced()


def test_no_spam_into_other_wallets():
    a, first = person()
    b, other = person()
    to_b = look(b, other)["address"]
    a.post(f"{API}/paper/accounts/{first}/funds", json={"currency": "ZZZ", "amount": "5"})
    assert send(a, first, to_b, "1", asset="ZZZ").status_code == 409  # not USD or a demo token
    key = uuid.uuid4().hex
    a.post(f"{API}/wallet/{first}/transfer", json={"to_address": to_b, "asset": "USD", "amount": "1",
                                                  "note": "click my link", "idempotency_key": key})
    assert look(b, other)["transfers"][0]["note"] == ""
