import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select, text

from app import bots, futures, indicators, security, simulator, worker
from app.config import settings
from app.db import SessionLocal, engine
from app.models import Bot, FuturesPosition

from conftest import new_client
from test_simulated_and_assistant import sim_account

API = "/api/v1"
D = Decimal


@pytest.fixture(autouse=True)
def reset_throttle():
    security._attempts.clear()


@pytest.fixture
def price(monkeypatch):
    box = {"value": D("100")}
    monkeypatch.setattr(simulator, "price", lambda i, at: box["value"])
    return box


def candle(close, i, high=None, low=None, open_=None):
    return {"time": i * 3600, "open": open_ or close, "high": high or close, "low": low or close,
            "close": close, "volume": 1000}


def test_indicator_basics():
    rows = [candle(float(i), i, high=i + 1.0, low=i - 1.0) for i in range(1, 121)]
    assert indicators.series("sma", rows, 3)[:4] == [None, None, 2.0, 3.0]
    assert indicators.series("rsi", rows)[-1] == 100.0
    assert indicators.series("roc", rows, 1)[1] == 100.0
    for name in indicators.PERIODS:
        full = indicators.series(name, rows)
        assert len(full) == len(rows) and full[-1] is not None, name
        assert full[:90] == indicators.series(name, rows[:90]), f"{name} looks ahead"
    # in a steady rise the parabolic stop stays below the lows
    assert all(s < r["low"] for s, r in zip(indicators.series("psar", rows)[3:], rows[3:]))


@pytest.mark.parametrize("interval", list(simulator.INTERVALS))
def test_all_timeframes(client, interval):
    instrument = client.get(f"{API}/instruments", params={"q": "XAU"}).json()[0]["id"]
    body = client.get(f"{API}/simulated/{instrument}",
                      params={"interval": interval, "count": 30, "show": "rsi,senkou_b,volume_sma"}).json()
    assert len(body["candles"]) == 30
    assert all(len(v) == 30 and None not in v for v in body["indicators"].values())
    steps = {b["time"] - a["time"] for a, b in zip(body["candles"], body["candles"][1:])}
    assert steps == {simulator.INTERVALS[interval]}


def future(t, side="long", contracts=1, key=None, contract="GOLD"):
    return t.c.post(f"{API}/futures/{t.account}", json={
        "contract": contract, "side": side, "contracts": contracts, "idempotency_key": key or uuid.uuid4().hex})


def state(t):
    return t.c.get(f"{API}/futures/{t.account}").json()


@pytest.mark.parametrize("side,exit_price,pnl", [("long", "110", "100"), ("short", "104", "-40"), ("short", "96", "40")])
def test_futures_profit_and_ledger(client, price, side, exit_price, pnl):
    t = sim_account(client)
    position = future(t, side).json()["id"]
    assert D(state(t)["available"]) == D("99900")  # 10 units x 100 x 10% margin
    price["value"] = D(exit_price)
    assert D(client.post(f"{API}/futures/{t.account}/{position}/close").json()["pnl"]) == D(pnl)
    after = state(t)
    assert D(after["cash"]) == D("100000") + D(pnl) == D(after["available"])
    assert D(t.state()["realised"]["USD"]) == D(pnl)
    assert client.post(f"{API}/futures/{t.account}/{position}/close").status_code == 409
    with engine.connect() as c:
        assert c.execute(text("select count(*) from (select transaction_id from ledger_entries "
                              "group by 1, currency having sum(amount) <> 0) x")).scalar() == 0


def test_futures_margin_is_reserved(client, price):
    t = sim_account(client)
    assert future(t, contracts=900).status_code == 201  # 90,000 held
    assert future(t, contracts=200).status_code == 409
    assert t.order("buy", "200").json()["status"] == "rejected"  # 20,000 > 10,000 free
    assert t.order("buy", "50").json()["status"] == "filled"


def test_liquidation(client, price):
    t = sim_account(client)
    future(t, contracts=10)  # notional 10,000, margin 1,000
    price["value"] = D("96")
    assert state(t)["positions"][0]["status"] == "open"
    price["value"] = D("94")
    after = state(t)
    assert after["positions"][0]["status"] == "liquidated" and D(after["cash"]) == D("99400")


def test_expiry_settles_at_expiry_price(client, monkeypatch):
    t = sim_account(client)
    monkeypatch.setattr(simulator, "price", lambda i, at: D("100"))
    future(t)
    with SessionLocal() as db:
        p = db.scalars(select(FuturesPosition).where(FuturesPosition.account_id == uuid.UUID(t.account))).one()
        p.expiry = datetime.now(timezone.utc) - timedelta(hours=1)
        db.commit()
        expiry = p.expiry
    monkeypatch.setattr(simulator, "price", lambda i, at: D("103") if at == expiry else D("50"))
    after = state(t)
    assert after["positions"][0]["status"] == "expired" and D(after["cash"]) == D("100030")


def test_futures_guards(client, price, monkeypatch):
    t = sim_account(client)
    first = future(t, key="same-key-123").json()
    assert future(t, key="same-key-123").json() == first
    assert future(t, "short", key="same-key-123").status_code == 409
    assert len(state(t)["positions"]) == 1
    assert new_client().get(f"{API}/futures/{t.account}").status_code == 404
    typed = client.post(f"{API}/paper/accounts", json={"name": "typed"}).json()["id"]
    assert client.get(f"{API}/futures/{typed}").status_code == 409
    monkeypatch.setattr(settings, "trading_suspended", True)
    assert future(t).status_code == 409


# always-true entry, never-true exit
STRATEGY = {"interval": "1h", "quantity": 2, "stop_loss_pct": 5, "take_profit_pct": 10,
            "entry": {"left": {"indicator": "price"}, "op": ">", "right": {"value": 0}},
            "exit": {"left": {"indicator": "price"}, "op": "<", "right": {"value": 0}}}


def test_backtest_fills_next_open_and_stops_first():
    rows = [candle(100.0, 0), candle(100.0, 1, open_=101.0), candle(100.0, 2, high=130.0, low=80.0)]
    result = bots.backtest(STRATEGY, rows, 1000, 0, 0)
    trade = result["last_trades"][0]
    assert trade["entry"] == 101.0 and trade["reason"] == "stop loss"
    assert trade["exit"] == pytest.approx(101 * 0.95)
    assert result["net_return_pct"] == pytest.approx(-2 * 101 * 0.05 / 10)


def test_crossing_rule():
    rule = {"left": {"indicator": "price"}, "op": "crosses_above", "right": {"value": 10}}
    rows = [candle(v, i) for i, v in enumerate([9.0, 11.0, 12.0, 8.0, 10.0, 11.0])]
    assert bots.signals(rule, rows) == [False, True, False, False, False, True]


def test_backtest_api(client):
    instrument = client.get(f"{API}/instruments", params={"q": "XAU"}).json()[0]["id"]
    body = {"instrument_id": instrument, "strategy": STRATEGY, "candles": 200}
    result = client.post(f"{API}/backtest", json=body).json()
    assert result["simulated"] is True and len(result["equity"]) == 199 and result["trades"] >= 0
    body["strategy"] = {**STRATEGY, "entry": {"left": {"indicator": "magic"}, "op": ">", "right": {"value": 1}}}
    assert client.post(f"{API}/backtest", json=body).status_code == 422


def make_bot(t, **changes):
    r = t.c.post(f"{API}/bots/{t.account}", json={
        "name": "b", "instrument_id": t.instrument, "strategy": {**STRATEGY, **changes}})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def bot_row(t):
    return t.c.get(f"{API}/bots/{t.account}").json()[0]


def next_candle(bot_id):
    """Pretend a new candle has finished since the bot last looked."""
    with SessionLocal() as db:
        db.get(Bot, uuid.UUID(bot_id)).last_candle -= 3600
        db.commit()


def test_bot_buys_once_per_candle_then_stops_out(client, price):
    t = sim_account(client)
    bot = make_bot(t)
    worker.process(uuid.UUID(t.account))
    assert t.state()["orders"] == []  # not started
    client.post(f"{API}/bots/{bot}/start")
    worker.process(uuid.UUID(t.account))
    assert t.state()["orders"] == []  # waits for a candle that finishes after the start
    next_candle(bot)
    worker.process(uuid.UUID(t.account))
    worker.process(uuid.UUID(t.account))
    assert [o["side"] for o in t.state()["orders"]] == ["buy"] and bot_row(t)["holding"] == "2"
    price["value"] = D("94")
    worker.process(uuid.UUID(t.account))
    assert bot_row(t)["holding"] == "0" and "stop loss" in bot_row(t)["log"][0]["message"]
    assert len(t.state()["orders"]) == 2  # does not buy straight back


def test_bot_daily_loss_limit(client, price):
    t = sim_account(client)
    bot = make_bot(t, max_daily_loss=10)
    client.post(f"{API}/bots/{bot}/start")
    next_candle(bot)
    worker.process(uuid.UUID(t.account))
    price["value"] = D("90")
    worker.process(uuid.UUID(t.account))
    worker.process(uuid.UUID(t.account))
    assert bot_row(t)["running"] is False and "loss limit" in bot_row(t)["log"][0]["message"]


def test_bot_never_sells_more_than_is_left(client, price):
    t = sim_account(client)
    bot = make_bot(t)
    client.post(f"{API}/bots/{bot}/start")
    next_candle(bot)
    worker.process(uuid.UUID(t.account))
    t.order("sell", "2")  # by hand
    price["value"] = D("120")
    worker.process(uuid.UUID(t.account))
    assert t.state()["positions"] == [] and sum(o["side"] == "sell" for o in t.state()["orders"]) == 1


def test_stop_all_and_ownership(client, price):
    t = sim_account(client)
    bot = make_bot(t)
    client.post(f"{API}/bots/{bot}/start")
    other = new_client()
    assert other.post(f"{API}/bots/{bot}/stop").status_code == 404
    assert other.post(f"{API}/bots/stop-all").json() == {"stopped": 0}
    assert client.delete(f"{API}/bots/{bot}").status_code == 409
    assert client.post(f"{API}/bots/stop-all").json() == {"stopped": 1}
    assert bot_row(t)["running"] is False
    assert client.delete(f"{API}/bots/{bot}").status_code == 204


def test_backtest_obeys_daily_limits():
    rows = [candle(100.0, i, high=100.0, low=90.0) for i in range(10)]  # stopped out every candle
    assert bots.backtest(STRATEGY, rows, 1000, 0, 0)["trades"] == 9
    assert bots.backtest({**STRATEGY, "max_daily_trades": 3}, rows, 1000, 0, 0)["trades"] == 3
    halted = bots.backtest({**STRATEGY, "max_daily_loss": 15}, rows, 1000, 0, 0)
    assert halted["trades"] == 2 and halted["stopped_by_loss_limit"]


def test_failing_bot_is_shut_down(client, price, monkeypatch):
    t = sim_account(client)
    bot = make_bot(t)
    client.post(f"{API}/bots/{bot}/start")
    next_candle(bot)
    monkeypatch.setattr(bots, "closed_candles", lambda *a: 1 / 0)
    worker.process(uuid.UUID(t.account))
    assert bot_row(t)["running"] is False and "system error" in bot_row(t)["log"][0]["message"]


def test_kill_switch_halts_bots(client, price, monkeypatch):
    t = sim_account(client)
    bot = make_bot(t)
    client.post(f"{API}/bots/{bot}/start")
    next_candle(bot)
    monkeypatch.setattr(settings, "trading_suspended", True)
    worker.process(uuid.UUID(t.account))
    assert t.state()["orders"] == []


def test_futures_loss_never_blocks_a_spot_sale(client, price):
    t = sim_account(client)
    assert t.order("buy", "500").json()["status"] == "filled"
    assert future(t, contracts=490).status_code == 201
    price["value"] = D("94.9")
    assert t.order("sell", "500").json()["status"] == "filled"


def test_spot_order_settles_dead_futures_first(client, monkeypatch):
    t = sim_account(client)
    monkeypatch.setattr(simulator, "price", lambda i, at: D("100"))
    future(t, contracts=500)
    with SessionLocal() as db:
        p = db.scalars(select(FuturesPosition).where(FuturesPosition.account_id == uuid.UUID(t.account))).one()
        p.expiry = datetime.now(timezone.utc) - timedelta(hours=1)
        db.commit()
        expiry = p.expiry
    monkeypatch.setattr(simulator, "price", lambda i, at: D("80") if at == expiry else D("100"))
    assert t.order("buy", "500").json()["status"] == "rejected"
    assert D(state(t)["available"]) == D("0")


def test_reserved_shares_do_not_make_a_bot_forget(client, price):
    t = sim_account(client)
    bot = make_bot(t)
    client.post(f"{API}/bots/{bot}/start")
    next_candle(bot)
    worker.process(uuid.UUID(t.account))
    waiting = t.order("sell", "2", "limit", "200").json()
    price["value"] = D("90")
    worker.process(uuid.UUID(t.account))
    worker.process(uuid.UUID(t.account))
    assert bot_row(t)["holding"] == "2"
    assert sum("reserved" in e["message"] for e in bot_row(t)["log"]) == 1
    client.post(f"{API}/paper/accounts/{t.account}/orders/{waiting['id']}/cancel")
    worker.process(uuid.UUID(t.account))  # same candle: the stop still goes through
    assert bot_row(t)["holding"] == "0"


def test_daily_loss_limit_on_daily_candles():
    rows = [{**candle(100.0, 0, high=100.0, low=90.0), "time": i * 86400} for i in range(10)]
    result = bots.backtest({**STRATEGY, "max_daily_loss": 5}, rows, 1000, 0, 0)
    assert result["trades"] == 1 and result["stopped_by_loss_limit"]


def test_backtest_uses_price_multiplier():
    rows = [candle(100.0, i) for i in range(5)]
    result = bots.backtest({**STRATEGY, "quantity": 100}, rows, 1000, 0, 0, multiplier=0.01)
    assert result["skipped_for_cash"] == 0 and result["still_holding"]


def test_limits_and_suspension(client, price, monkeypatch):
    t = sim_account(client)
    ids = [future(t).json()["id"] for _ in range(20)]
    assert future(t).status_code == 409
    for _ in range(50):
        assert t.order("buy", "1", "limit", "1").json()["status"] == "open"
    assert t.order("buy", "1", "limit", "1").json()["status"] == "rejected"
    for _ in range(10):
        make_bot(t)
    assert client.post(f"{API}/bots/{t.account}", json={
        "name": "b", "instrument_id": t.instrument, "strategy": STRATEGY}).status_code == 409
    monkeypatch.setattr(settings, "trading_suspended", True)
    assert client.post(f"{API}/futures/{t.account}/{ids[0]}/close").status_code == 409


def test_account_limit(client):
    for _ in range(9):  # the demo wallet is the first
        assert client.post(f"{API}/paper/accounts", json={"name": "a"}).status_code == 201
    assert client.post(f"{API}/paper/accounts", json={"name": "a"}).status_code == 409


def test_contracts_list_has_book_source(client):
    first = client.get(f"{API}/futures/contracts").json()["contracts"][0]
    assert client.get(f"{API}/simulated/{first['instrument_id']}/book").json()["simulated"] is True
