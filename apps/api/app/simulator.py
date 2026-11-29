"""Invented practice prices. They are NOT market data and have no relation to real prices.

A price is a pure function of (instrument, time), so everyone sees the same series, nothing
needs storing and charts agree with fills. Every instrument hovers around 100 (bonds too).
The simulated market never closes.
"""
import hashlib
import math
from datetime import datetime, timedelta, timezone
from decimal import Decimal

DAY = 86400
# (period in seconds, size of swing): slow trends down to minute-level noise
LAYERS = ((90 * DAY, 0.20), (21 * DAY, 0.09), (5 * DAY, 0.045), (DAY, 0.018), (3600, 0.005), (300, 0.0015))


def _random(*parts) -> float:
    """Repeatable number in [-1, 1)."""
    digest = hashlib.sha256(":".join(map(str, parts)).encode()).digest()
    return int.from_bytes(digest[:7], "big") / 2**55 - 1


def price(instrument_id, at: datetime) -> Decimal:
    seconds = int(at.timestamp())
    total = 0.0
    for period, size in LAYERS:
        index, into = divmod(seconds, period)
        t = into / period
        smooth = t * t * (3 - 2 * t)
        a, b = _random(instrument_id, period, index), _random(instrument_id, period, index + 1)
        total += size * (a + (b - a) * smooth)
    return Decimal(f"{100 * math.exp(total):.4f}")


def daily_candles(instrument_id, until: datetime, days: int) -> list[dict]:
    today = until.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    candles = []
    for back in range(days - 1, -1, -1):
        start = today - timedelta(days=back)
        end = min(start + timedelta(days=1), until)  # today's candle stops at "now"
        samples = [price(instrument_id, start + (end - start) * i / 48) for i in range(49)]
        candles.append({
            "time": start.date().isoformat(),
            "open": float(samples[0]), "high": float(max(samples)),
            "low": float(min(samples)), "close": float(samples[-1]),
            "volume": int(50_000 + 45_000 * _random(instrument_id, "volume", start.date())),
        })
    return candles
