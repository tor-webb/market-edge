from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from .. import simulator
from ..db import get_db
from ..models import User, now
from ..security import current_user
from .markets import instrument_out, visible_instrument

router = APIRouter(prefix="/simulated", tags=["simulated prices (not market data)"])


@router.get("/{instrument_id}")
def series(instrument_id: UUID, days: int = Query(default=180, ge=2, le=365),
           user: User = Depends(current_user), db: Session = Depends(get_db)):
    instrument = visible_instrument(db, user, instrument_id)
    at = now()
    return {"simulated": True, "instrument": instrument_out(instrument),
            "price": str(simulator.price(instrument.id, at)), "at": at,
            "candles": simulator.daily_candles(instrument.id, at, days)}
