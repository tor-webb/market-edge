from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import futures, simulator, trading, wallet
from ..db import get_db
from ..models import (AuditLog, Instrument, LedgerTransaction, Order, PaperAccount, Position,
                      Price, User, now)
from ..security import current_user, throttle
from .markets import instrument_out, visible_instrument

router = APIRouter(prefix="/paper", tags=["paper trading (simulated)"])


def amount(**kw):
    return Field(max_digits=18, decimal_places=8, **kw)


def own_account(db: Session, user: User, account_id: UUID) -> PaperAccount:
    account = db.get(PaperAccount, account_id)
    if not account or account.user_id != user.id:
        raise HTTPException(404, "Paper account not found")
    return trading.lock_account(db, account_id)


def text(value: Decimal | None):
    return None if value is None else f"{value.normalize():f}"


class NewAccount(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    commission_rate: Decimal = amount(default=Decimal("0"), ge=0, le=Decimal("0.1"))
    slippage_rate: Decimal = amount(default=Decimal("0"), ge=0, le=Decimal("0.1"))
    price_source: Literal["manual", "simulated"] = "manual"  # fixed for the life of the account


@router.get("/accounts")
def accounts(user: User = Depends(current_user), db: Session = Depends(get_db)):
    wallet.ensure_demo(db, user.id)
    found = db.scalars(select(PaperAccount).where(PaperAccount.user_id == user.id)
                       .order_by(PaperAccount.created_at))
    return [{"id": a.id, "name": a.name, "commission_rate": text(a.commission_rate),
             "slippage_rate": text(a.slippage_rate), "price_source": a.price_source} for a in found]


@router.post("/accounts", status_code=201)
def create_account(body: NewAccount, user: User = Depends(current_user), db: Session = Depends(get_db)):
    wallet.ensure_demo(db, user.id)
    wallet.lock_user(db, user.id)
    if len(db.scalars(select(PaperAccount.id).where(PaperAccount.user_id == user.id)).all()) >= wallet.MAX_ACCOUNTS:
        raise HTTPException(409, f"You can have at most {wallet.MAX_ACCOUNTS} paper accounts")
    account = PaperAccount(user_id=user.id, **body.model_dump())
    db.add(account)
    db.commit()
    return {"id": account.id}


class Funding(BaseModel):
    currency: str = Field(pattern="^[A-Z]{3}$")
    amount: Decimal = amount(gt=0, le=Decimal("1000000000"))


@router.post("/accounts/{account_id}/funds", status_code=201)
def add_funds(account_id: UUID, body: Funding, user: User = Depends(current_user), db: Session = Depends(get_db)):
    own_account(db, user, account_id)
    throttle(f"funds:{user.id}", limit=20, window=3600)
    trading.post(db, account_id, "virtual_funds", "Virtual funds added", body.currency,
                 {"cash": body.amount, "capital": -body.amount})
    db.add(AuditLog(user_id=user.id, action="paper_funds", detail=f"{body.currency} {body.amount}"))
    db.commit()
    return {"ok": True}


@router.get("/accounts/{account_id}")
def summary(account_id: UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    account = own_account(db, user, account_id)
    futures.check(db, account)
    trading.run_simulated(db, account)
    cash = [{"currency": c, "total": text(v),
             "reserved": text(trading.reserved_cash(db, account, c)),
             "available": text(v - trading.reserved_cash(db, account, c))}
            for c, v in sorted(trading.balances(db, account_id).items())]
    positions = []
    for p in db.scalars(select(Position).where(Position.account_id == account_id)):
        instrument = db.get(Instrument, p.instrument_id)
        if account.price_source == "simulated":
            last_price, priced_at = simulator.price(instrument.id, now()), now()
        else:
            last = trading.latest_price(db, user.id, instrument.id)
            last_price, priced_at = (last.price, last.created_at) if last else (None, None)
        value = (None if last_price is None
                 else trading.money(p.quantity * last_price * instrument.price_multiplier))
        positions.append({"instrument": instrument_out(instrument), "quantity": text(p.quantity),
                          "cost": text(p.cost), "last_price": text(last_price),
                          "priced_at": priced_at, "value": text(value),
                          "unrealised": text(value - p.cost) if value is not None else None})
    # ledger convention: a gain is a negative (credit) balance
    realised = {c: text(-v) for c, v in trading.balances(db, account_id, "realised_pnl").items()}
    fees = {c: text(v) for c, v in trading.balances(db, account_id, "fees").items()}
    history = db.scalars(select(LedgerTransaction).where(LedgerTransaction.account_id == account_id)
                         .order_by(LedgerTransaction.created_at.desc()).limit(50))
    orders = db.scalars(select(Order).where(Order.account_id == account_id)
                        .order_by(Order.created_at.desc()).limit(100))
    result = {
        "simulated": True, "price_source": account.price_source, "cash": cash, "positions": positions, "realised": realised, "fees": fees,
        "history": [{"kind": h.kind, "memo": h.memo, "at": h.created_at} for h in history],
        "orders": [{"id": o.id, "symbol": db.get(Instrument, o.instrument_id).symbol, "side": o.side,
                    "order_type": o.order_type, "quantity": text(o.quantity),
                    "trigger_price": text(o.trigger_price), "fill_price": text(o.fill_price),
                    "fee": text(o.fee), "status": o.status, "reason": o.reason, "note": o.note,
                    "at": o.created_at} for o in orders],
    }
    db.commit()  # keeps any simulated fills, and releases the account lock
    return result


class NewOrder(BaseModel):
    instrument_id: UUID
    idempotency_key: str = Field(min_length=8, max_length=64)
    side: Literal["buy", "sell"]
    order_type: Literal["market", "limit", "stop"]
    quantity: Decimal = amount(gt=0)
    trigger_price: Decimal | None = amount(default=None, gt=0)
    note: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def price_matches_type(self):
        if (self.order_type == "market") != (self.trigger_price is None):
            raise ValueError("Limit and stop orders need a price; market orders must not have one")
        return self


@router.post("/accounts/{account_id}/orders", status_code=201)
def place_order(account_id: UUID, body: NewOrder, user: User = Depends(current_user), db: Session = Depends(get_db)):
    account = own_account(db, user, account_id)
    existing = db.scalars(select(Order).where(Order.account_id == account_id,
                                              Order.idempotency_key == body.idempotency_key)).first()
    if existing:
        same = (existing.instrument_id, existing.side, existing.order_type, existing.quantity,
                existing.trigger_price) == (body.instrument_id, body.side, body.order_type,
                                            body.quantity, body.trigger_price)
        if not same:
            raise HTTPException(409, "That idempotency key was used for a different order")
        order = existing
    else:
        instrument = visible_instrument(db, user, body.instrument_id)
        order = Order(account_id=account_id, **body.model_dump())
        trading.place(db, account, instrument, order)
        db.add(AuditLog(user_id=user.id, action="paper_order", detail=f"{order.id} {order.status}"))
        db.commit()
    return {"id": order.id, "status": order.status, "reason": order.reason, "fill_price": text(order.fill_price)}


@router.post("/accounts/{account_id}/orders/{order_id}/cancel")
def cancel(account_id: UUID, order_id: UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    own_account(db, user, account_id)
    order = db.get(Order, order_id)
    if not order or order.account_id != account_id:
        raise HTTPException(404, "Order not found")
    if order.status != "open":
        raise HTTPException(409, f"Order is already {order.status}")
    order.status = "cancelled"
    db.add(AuditLog(user_id=user.id, action="paper_cancel", detail=str(order.id)))
    db.commit()
    return {"status": order.status}


class ManualPrice(BaseModel):
    instrument_id: UUID
    price: Decimal = amount(gt=0)


@router.post("/prices", status_code=201)
def record_price(body: ManualPrice, user: User = Depends(current_user), db: Session = Depends(get_db)):
    visible_instrument(db, user, body.instrument_id)
    db.add(Price(user_id=user.id, **body.model_dump()))
    db.flush()
    trading.evaluate(db, user.id, body.instrument_id, body.price)
    db.commit()
    return {"source": "manual"}


@router.get("/prices/{instrument_id}")
def get_price(instrument_id: UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    visible_instrument(db, user, instrument_id)
    last = trading.latest_price(db, user.id, instrument_id)
    return {"source": "manual", "price": text(last.price) if last else None,
            "at": last.created_at if last else None,
            "usable": trading.fresh_price(db, user.id, instrument_id) is not None}
