from datetime import timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import indicators, simulator
from ..db import get_db
from ..models import Instrument, User, now
from ..security import current_user
from .markets import instrument_out, visible_instrument

router = APIRouter(prefix="/simulated", tags=["simulated prices (not market data)"])


@router.get("")
def overview(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Latest simulated price, change since 00:00 UTC and the last 24 hours, for the shared list."""
    at = now()
    midnight = at.replace(hour=0, minute=0, second=0, microsecond=0)
    items = []
    for instrument in db.scalars(select(Instrument).where(Instrument.owner_id.is_(None))
                                 .order_by(Instrument.asset_class, Instrument.symbol).limit(40)):
        last = simulator.price(instrument.id, at)
        opening = simulator.price(instrument.id, midnight)
        items.append({**instrument_out(instrument), "price": str(last),
                      "change": round(float((last - opening) / opening * 100), 2),
                      "spark": [float(simulator.price(instrument.id, at - timedelta(hours=h)))
                                for h in range(24, -1, -1)]})
    return {"simulated": True, "items": items}


@router.get("/{instrument_id}")
def series(instrument_id: UUID, count: int = Query(default=180, ge=2, le=500),
           interval: str = Query(default="1d", pattern="^(5m|15m|30m|1h|4h|1d|1w)$"),
           show: str = Query(default="", max_length=200),
           user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Candles plus any requested indicators (comma separated names)."""
    instrument = visible_instrument(db, user, instrument_id)
    names = [n for n in show.split(",") if n]
    if any(n not in indicators.PERIODS for n in names):
        raise HTTPException(422, "Unknown indicator")
    at = now()
    warm = 150 if names else 0  # extra history so indicators are settled where they are shown
    candles = simulator.candles(instrument.id, at, count + warm, interval)
    values = {n: indicators.series(n, candles)[-count:] for n in names}
    return {"simulated": True, "instrument": instrument_out(instrument), "interval": interval,
            "price": str(simulator.price(instrument.id, at)), "at": at,
            "candles": candles[-count:], "indicators": values}


@router.get("/{instrument_id}/book")
def book(instrument_id: UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """An INVENTED order book and trade list around the simulated price. No real buyers or sellers."""
    instrument = visible_instrument(db, user, instrument_id)
    at = now()
    mid = float(simulator.price(instrument.id, at))
    bucket = int(at.timestamp()) // 3  # changes every three seconds
    tick = max(round(mid * 0.0004, 4), 0.0001)
    half = tick * (1 + (simulator._random(instrument.id, "spread", bucket) + 1) / 2)

    def side(name: str, sign: int):
        total, out = 0.0, []
        for i in range(14):
            size = round((0.2 + (simulator._random(instrument.id, name, i, bucket) + 1) / 2 * 1.8) * (1 + i * 0.1) * 10, 3)
            total += size
            out.append({"price": f"{mid + sign * (half + i * tick):.4f}", "size": f"{size:.3f}", "total": f"{total:.3f}"})
        return out

    trades = []
    for k in range(14):
        when = at - timedelta(seconds=k * 7)
        r = simulator._random(instrument.id, "trade", int(when.timestamp()))
        trades.append({"at": when, "price": f"{float(simulator.price(instrument.id, when)) + r * tick:.4f}",
                       "size": f"{(abs(r) * 2 + 0.05) * 10:.3f}", "side": "buy" if r >= 0 else "sell"})
    return {"simulated": True, "mid": f"{mid:.4f}", "spread": f"{2 * half:.4f}",
            "bids": side("bid", -1), "asks": side("ask", 1), "trades": trades}
