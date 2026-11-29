"""Invented practice prices. They are NOT market data and have no relation to real prices.

A price is a pure function of (instrument, time), so everyone sees the same series, nothing
needs storing and charts agree with fills. Every instrument hovers around 100 (bonds too).
The simulated market never closes.
"""
import hashlib
import math
from datetime import datetime, timezone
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


# Nothing shorter than 5 minutes: the simulator has no finer detail to show.
INTERVALS = {"5m": 300, "15m": 900, "30m": 1800, "1h": 3600, "4h": 4 * 3600, "1d": DAY, "1w": 7 * DAY}
MONDAY = 4 * DAY  # 1970-01-05, so weekly candles start on Mondays
SAMPLES = 24


def candles(instrument_id, until: datetime, count: int, interval: str = "1d") -> list[dict]:
    """Oldest first. The last candle is still forming and stops at `until`."""
    size, now = INTERVALS[interval], int(until.timestamp())
    offset = MONDAY if interval == "1w" else 0
    current = (now - offset) // size * size + offset
    out = []
    for back in range(count - 1, -1, -1):
        start = current - back * size
        end = min(start + size, now)
        samples = [price(instrument_id, datetime.fromtimestamp(start + (end - start) * i / SAMPLES, timezone.utc))
                   for i in range(SAMPLES + 1)]
        out.append({"time": start, "open": float(samples[0]), "high": float(max(samples)),
                    "low": float(min(samples)), "close": float(samples[-1]),
                    "volume": int(50_000 + 45_000 * _random(instrument_id, "volume", interval, start))})
    return out
