from datetime import timedelta
from decimal import Decimal

import anthropic
import httpx2
import pytest

from app import simulator
from app.config import settings
from app.models import now
from app.routers import assistant

from conftest import Trader


def sim_account(client):
    t = Trader(client, funds=None)
    t.account = client.post("/api/v1/paper/accounts",
                            json={"name": "sim", "price_source": "simulated"}).json()["id"]
    t.base = f"/api/v1/paper/accounts/{t.account}"
    client.post(f"{t.base}/funds", json={"currency": "USD", "amount": "100000"})
    return t


def test_simulator_is_repeatable_and_consistent(client):
    at = now()
    assert simulator.price("x", at) == simulator.price("x", at) != simulator.price("y", at)
    candles = simulator.candles("x", at, 30)
    assert len(candles) == 30
    assert all(c["low"] <= min(c["open"], c["close"]) and c["high"] >= max(c["open"], c["close"]) for c in candles)
    assert candles[-1]["close"] == float(simulator.price("x", at))
    assert candles[-2]["close"] == candles[-1]["open"]
    prices = [simulator.price("x", at - timedelta(days=d)) for d in range(720)]
    assert all(50 < p < 200 for p in prices)


def test_simulated_series_is_labelled(client):
    instrument = client.get("/api/v1/instruments", params={"q": "SCOM"}).json()[0]["id"]
    body = client.get(f"/api/v1/simulated/{instrument}", params={"count": 5}).json()
    assert body["simulated"] is True and len(body["candles"]) == 5


def test_simulated_account_fills_without_typed_prices(client):
    t = sim_account(client)
    result = t.order("buy", "1").json()
    assert result["status"] == "filled" and Decimal(result["fill_price"]) > 0
    state = t.state()
    assert state["price_source"] == "simulated" and state["positions"][0]["value"]


def test_waiting_simulated_order_fills_when_checked(client, monkeypatch):
    t = sim_account(client)
    monkeypatch.setattr(simulator, "price", lambda i, at: Decimal("100"))
    assert t.order("buy", "1", "limit", "90").json()["status"] == "open"
    assert t.state()["orders"][0]["status"] == "open"
    monkeypatch.setattr(simulator, "price", lambda i, at: Decimal("85"))
    assert t.state()["orders"][0]["status"] == "filled"
    assert t.state()["orders"][0]["fill_price"] == "85"  # persisted


def test_typed_prices_never_touch_simulated_accounts(client, monkeypatch):
    t = sim_account(client)
    monkeypatch.setattr(simulator, "price", lambda i, at: Decimal("100"))
    t.order("buy", "1", "limit", "90")
    t.price("1")
    assert t.state()["orders"][0]["status"] == "open"


def chat(client, text="What is a limit order?"):
    return client.post("/api/v1/assistant", json={"messages": [{"role": "user", "content": text}]})


def test_assistant_unconfigured(client):
    assert client.get("/api/v1/assistant").json() == {"configured": False}
    assert chat(client).status_code == 503


@pytest.fixture
def configured(monkeypatch):
    monkeypatch.setattr(settings, "anthropic_api_key", "test-key-not-real")


def test_assistant_request_shape(client, configured, monkeypatch):
    seen = {}

    def handler(request):
        seen.update(url=str(request.url), body=request.read())
        return httpx2.Response(200, json={
            "id": "msg_1", "type": "message", "role": "assistant", "model": settings.ai_model,
            "content": [{"type": "text", "text": "It sets the worst price you accept."}],
            "stop_reason": "end_turn", "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1}})

    real = anthropic.Anthropic
    monkeypatch.setattr(assistant.anthropic, "Anthropic", lambda **kw: real(
        http_client=httpx2.Client(transport=httpx2.MockTransport(handler)), **kw))
    assert chat(client).json() == {"reply": "It sets the worst price you accept."}
    assert seen["url"].endswith("/v1/messages") and b"claude-haiku-5-5" in seen["body"]
    assert client.get("/api/v1/auth/me").json()["email"].encode() not in seen["body"]


def test_assistant_failure_and_limit(client, configured, monkeypatch):
    def broken(messages):
        raise anthropic.APIConnectionError(request=httpx2.Request("POST", "https://example.invalid"))

    monkeypatch.setattr(assistant, "ask", broken)
    assert chat(client).status_code == 502
    monkeypatch.setattr(settings, "ai_user_daily_limit", 1)
    assert chat(client).status_code == 429


def test_assistant_total_limit_and_bad_history(client, configured, monkeypatch):
    monkeypatch.setattr(settings, "ai_total_daily_limit", 0)
    assert chat(client).status_code == 429
    bad = {"messages": [{"role": "assistant", "content": "hi"}]}
    assert client.post("/api/v1/assistant", json=bad).status_code == 422
    assert client.post("/api/v1/assistant", json={"messages": [{"role": "system", "content": "x"}]}).status_code == 422


def test_simulated_book_is_labelled_and_sane(client):
    i = client.get("/api/v1/instruments", params={"q": "XAU"}).json()[0]["id"]
    b = client.get(f"/api/v1/simulated/{i}/book").json()
    assert b["simulated"] is True and len(b["bids"]) == len(b["asks"]) == 14
    assert float(b["bids"][0]["price"]) < float(b["mid"]) < float(b["asks"][0]["price"])
    assert all(float(x["price"]) > float(y["price"]) for x, y in zip(b["bids"], b["bids"][1:]))
