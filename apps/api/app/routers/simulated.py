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
