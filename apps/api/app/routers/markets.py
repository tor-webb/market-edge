from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Exchange, Instrument, User, WatchlistItem
from ..security import current_user

router = APIRouter(tags=["markets"])
AssetClass = Literal["equity", "forex", "crypto", "etf", "fund", "bond", "commodity"]


def row(obj, *fields):
    return {f: getattr(obj, f) for f in fields}


def instrument_out(i: Instrument):
    return {**row(i, "id", "asset_class", "symbol", "name", "exchange_code", "currency"),
            "price_multiplier": str(i.price_multiplier), "custom": i.owner_id is not None}


def visible_instrument(db: Session, user: User, instrument_id: UUID) -> Instrument:
    instrument = db.get(Instrument, instrument_id)
    if not instrument or instrument.owner_id not in (None, user.id):
        raise HTTPException(404, "Instrument not found")
    return instrument


@router.get("/exchanges")
def exchanges(db: Session = Depends(get_db)):
    return [row(e, "code", "name", "country", "region", "currency", "timezone",
                "data_status", "execution_status")
            for e in db.scalars(select(Exchange).order_by(Exchange.region, Exchange.name))]


@router.get("/instruments")
def instruments(q: str = "", asset_class: AssetClass | None = None, exchange: str | None = None,
                user: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = select(Instrument).where(or_(Instrument.owner_id.is_(None), Instrument.owner_id == user.id))
    if q:
        stmt = stmt.where(or_(Instrument.symbol.icontains(q, autoescape=True),
                              Instrument.name.icontains(q, autoescape=True)))
    if asset_class:
        stmt = stmt.where(Instrument.asset_class == asset_class)
    if exchange:
        stmt = stmt.where(Instrument.exchange_code == exchange)
    return [instrument_out(i) for i in db.scalars(stmt.order_by(Instrument.symbol).limit(200))]


class NewInstrument(BaseModel):
    asset_class: AssetClass
    symbol: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=120)
    currency: str = Field(pattern="^[A-Z]{3}$")
    exchange_code: str | None = None


@router.post("/instruments", status_code=201)
def add_instrument(body: NewInstrument, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Add a private instrument, so any listing can be paper traded."""
    if body.exchange_code and not db.get(Exchange, body.exchange_code):
        raise HTTPException(422, "Unknown exchange")
    instrument = Instrument(**body.model_dump(), owner_id=user.id,
                            price_multiplier=Decimal("0.01" if body.asset_class == "bond" else "1"))
    db.add(instrument)
    db.commit()
    return instrument_out(instrument)


@router.get("/watchlist")
def watchlist(user: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = (select(Instrument).join(WatchlistItem, WatchlistItem.instrument_id == Instrument.id)
            .where(WatchlistItem.user_id == user.id).order_by(Instrument.symbol))
    return [instrument_out(i) for i in db.scalars(stmt)]


@router.put("/watchlist/{instrument_id}", status_code=204)
def watch(instrument_id: UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    visible_instrument(db, user, instrument_id)
    db.merge(WatchlistItem(user_id=user.id, instrument_id=instrument_id))
    db.commit()


@router.delete("/watchlist/{instrument_id}", status_code=204)
def unwatch(instrument_id: UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if item := db.get(WatchlistItem, (user.id, instrument_id)):
        db.delete(item)
        db.commit()
