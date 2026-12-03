from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import bots, futures, indicators, simulator, trading
from ..config import settings
from ..db import get_db
from ..models import AuditLog, Bot, BotLog, FuturesPosition, Instrument, PaperAccount, User, now
from ..security import current_user, throttle
from .markets import visible_instrument
from .paper import own_account, text

router = APIRouter(tags=["practice futures and bots (simulated)"])
MAX_BOTS = 10
MAX_POSITIONS = 20


def simulated_account(db: Session, user: User, account_id: UUID) -> PaperAccount:
    account = own_account(db, user, account_id)  # also locks the row
    if account.price_source != "simulated":
        raise HTTPException(409, "This needs a paper account with simulated prices")
    return account


# --- futures ---

@router.get("/futures/contracts")
def contracts(user: User = Depends(current_user), db: Session = Depends(get_db)):
    at = now()
    return {"simulated": True, "initial_margin": str(futures.INITIAL_MARGIN),
            "maintenance_margin": str(futures.MAINTENANCE_MARGIN), "currency": futures.CURRENCY,
            "expiries": futures.expiries(at),
            "contracts": [{"code": code, "instrument_id": futures.underlying(db, code).id, "name": name, "units": units, "price": text(futures.price(db, code, at))}
                          for code, (name, _, units) in futures.CONTRACTS.items()]}


@router.get("/futures/{account_id}")
def positions(account_id: UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    account = simulated_account(db, user, account_id)
    futures.check(db, account)
    rows = db.scalars(select(FuturesPosition).where(FuturesPosition.account_id == account.id)
                      .order_by((FuturesPosition.status != "open"), FuturesPosition.opened_at.desc()).limit(50))
    out = []
    for p in rows:
        mark = futures.price(db, p.contract, now()) if p.status == "open" else p.exit_price
        out.append({"id": p.id, "contract": p.contract, "expiry": p.expiry, "contracts": p.signed_contracts,
                    "entry_price": text(p.entry_price), "price": text(mark), "margin": text(p.margin),
                    "status": p.status, "pnl": text(futures.profit(p, mark) if p.status == "open" else p.pnl)})
    cash = trading.balances(db, account.id).get(futures.CURRENCY, Decimal("0"))
    result = {"positions": out, "cash": text(cash),
              "available": text(cash - trading.reserved_cash(db, account, futures.CURRENCY))}
    db.commit()
    return result


class OpenFuture(BaseModel):
    contract: Literal["GOLD", "SILVER", "BTC", "EURUSD", "SPY"]
    side: Literal["long", "short"]
    contracts: int = Field(ge=1, le=1000)
    expiry_index: int = Field(default=0, ge=0, le=1)
    idempotency_key: str = Field(min_length=8, max_length=64)


@router.post("/futures/{account_id}", status_code=201)
def open_future(account_id: UUID, body: OpenFuture, user: User = Depends(current_user), db: Session = Depends(get_db)):
    account = simulated_account(db, user, account_id)
    signed = body.contracts if body.side == "long" else -body.contracts
    existing = db.scalars(select(FuturesPosition).where(
        FuturesPosition.account_id == account.id, FuturesPosition.idempotency_key == body.idempotency_key)).first()
    if existing:
        if (existing.contract, existing.signed_contracts) != (body.contract, signed):
            raise HTTPException(409, "That idempotency key was used for a different order")
        return {"id": existing.id}
    if settings.trading_suspended:
        raise HTTPException(409, "Trading is suspended")
    futures.check(db, account)
    if len(futures.open_positions(db, account.id)) >= MAX_POSITIONS:
        raise HTTPException(409, f"At most {MAX_POSITIONS} futures positions can be open on one account")
    at = now()
    price = futures.price(db, body.contract, at)
    price = trading.money(price * (1 + account.slippage_rate if signed > 0 else 1 - account.slippage_rate))
    value = price * body.contracts * futures.CONTRACTS[body.contract][2]
    margin, fee = trading.money(value * futures.INITIAL_MARGIN), trading.money(value * account.commission_rate)
    free = (trading.balances(db, account.id).get(futures.CURRENCY, Decimal("0"))
            - trading.reserved_cash(db, account, futures.CURRENCY))
    if margin + fee > free:
        raise HTTPException(409, f"Needs {margin + fee:.2f} {futures.CURRENCY} of free virtual cash")
    position = FuturesPosition(account_id=account.id, contract=body.contract,
                               expiry=futures.expiries(at)[body.expiry_index], idempotency_key=body.idempotency_key,
                               signed_contracts=signed, entry_price=price, margin=margin)
    db.add(position)
    if fee:
        trading.post(db, account.id, "futures", f"open {body.contract} future", futures.CURRENCY,
                     {"cash": -fee, "fees": fee})
    db.flush()
    db.add(AuditLog(user_id=user.id, action="futures_open", detail=str(position.id)))
    db.commit()
    return {"id": position.id}


@router.post("/futures/{account_id}/{position_id}/close")
def close_future(account_id: UUID, position_id: UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    account = simulated_account(db, user, account_id)
    futures.check(db, account)
    position = db.get(FuturesPosition, position_id)
    if not position or position.account_id != account.id:
        raise HTTPException(404, "Position not found")
    if position.status != "open":
        db.commit()  # keep an expiry or liquidation that just happened
        raise HTTPException(409, f"Position is already {position.status}")
    if settings.trading_suspended:
        db.commit()
        raise HTTPException(409, "Trading is suspended")
    price = futures.price(db, position.contract, now())
    slip = account.slippage_rate
    price = trading.money(price * (1 - slip if position.signed_contracts > 0 else 1 + slip))
    futures.close(db, account, position, price, "closed")
    db.add(AuditLog(user_id=user.id, action="futures_close", detail=str(position.id)))
    db.commit()
    return {"pnl": text(position.pnl)}


# --- bots ---

class Operand(BaseModel):
    indicator: str | None = None
    period: int | None = Field(default=None, ge=2, le=100)
    value: float | None = Field(default=None, ge=-1e12, le=1e12, allow_inf_nan=False)

    @model_validator(mode="after")
    def one_kind(self):
        if (self.indicator is None) == (self.value is None):
            raise ValueError("Give an indicator or a number")
        if self.indicator is not None and self.indicator not in indicators.PERIODS:
            raise ValueError("Unknown indicator")
        if self.period and (self.indicator is None or indicators.PERIODS[self.indicator] is None):
            raise ValueError("That has no period to set")
        return self


class Rule(BaseModel):
    left: Operand
    op: Literal[">", "<", "crosses_above", "crosses_below"]
    right: Operand


class Strategy(BaseModel):
    interval: Literal["5m", "15m", "30m", "1h", "4h", "1d"]
    entry: Rule
    exit: Rule
    quantity: float = Field(gt=0, le=1e9, allow_inf_nan=False)
    stop_loss_pct: float | None = Field(default=None, gt=0, lt=100)
    take_profit_pct: float | None = Field(default=None, gt=0, le=1000)
    max_daily_trades: int = Field(default=10, ge=1, le=100)
    max_daily_loss: float | None = Field(default=None, gt=0, le=1e12)

    @model_validator(mode="after")
    def eight_places(self):
        if round(self.quantity, 8) != self.quantity:
            raise ValueError("Quantity may have at most 8 decimal places")
        return self


def stored(strategy: Strategy) -> dict:
    return strategy.model_dump(exclude_none=True)


class Backtest(BaseModel):
    instrument_id: UUID
    strategy: Strategy
    candles: int = Field(default=500, ge=100, le=1000)
    capital: float = Field(default=100000, gt=0, le=1e12, allow_inf_nan=False)
    commission_pct: float = Field(default=0.1, ge=0, le=10)
    slippage_pct: float = Field(default=0.05, ge=0, le=10)


@router.post("/backtest")
def backtest(body: Backtest, user: User = Depends(current_user), db: Session = Depends(get_db)):
    instrument = visible_instrument(db, user, body.instrument_id)
    throttle(f"backtest:{user.id}", limit=20, window=60)
    multiplier = float(instrument.price_multiplier)
    instrument_id = instrument.id
    db.commit()  # free the connection while computing
    warm = 150
    candles = simulator.candles(instrument_id, now(), body.candles + warm + 1, body.strategy.interval)[:-1]
    strategy = stored(body.strategy)
    # indicators warm up on the extra candles, but no trade is taken there
    trimmed = candles[-body.candles:]
    full_entry = bots.signals(strategy["entry"], candles)[-body.candles:]
    full_exit = bots.signals(strategy["exit"], candles)[-body.candles:]
    result = bots.backtest(strategy, trimmed, body.capital, body.commission_pct / 100,
                           body.slippage_pct / 100, full_entry, full_exit, multiplier)
    return {"simulated": True, **result}


class NewBot(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    instrument_id: UUID
    strategy: Strategy


def own_bot(db: Session, user: User, bot_id: UUID) -> tuple[PaperAccount, Bot]:
    bot = db.get(Bot, bot_id)
    account = db.get(PaperAccount, bot.account_id) if bot else None
    if not account or account.user_id != user.id:
        raise HTTPException(404, "Bot not found")
    account = trading.lock_account(db, account.id)
    return account, db.get(Bot, bot_id, populate_existing=True)


@router.post("/bots/stop-all")
def stop_all(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Emergency stop. Holdings are left as they are."""
    mine = db.scalars(select(PaperAccount.id).where(PaperAccount.user_id == user.id).order_by(PaperAccount.id))
    stopped = 0
    for account_id in mine.all():
        trading.lock_account(db, account_id)
        for bot in db.scalars(select(Bot).where(Bot.account_id == account_id, Bot.running)
                              .execution_options(populate_existing=True)):
            bot.running = False
            bots.note(db, bot, "Stopped by stop all")
            stopped += 1
    db.add(AuditLog(user_id=user.id, action="bots_stop_all", detail=str(stopped)))
    db.commit()
    return {"stopped": stopped}


@router.get("/bots/{account_id}")
def list_bots(account_id: UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    account = simulated_account(db, user, account_id)
    out = []
    for bot in db.scalars(select(Bot).where(Bot.account_id == account.id).order_by(Bot.created_at)):
        logs = db.scalars(select(BotLog).where(BotLog.bot_id == bot.id).order_by(BotLog.created_at.desc()).limit(10))
        out.append({"id": bot.id, "name": bot.name, "symbol": db.get(Instrument, bot.instrument_id).symbol,
                    "strategy": bot.strategy, "running": bot.running, "checked_at": bot.checked_at, "holding": text(bot.holding),
                    "entry_price": text(bot.entry_price), "log": [{"at": e.created_at, "message": e.message} for e in logs]})
    return out


@router.post("/bots/{account_id}", status_code=201)
def create_bot(account_id: UUID, body: NewBot, user: User = Depends(current_user), db: Session = Depends(get_db)):
    # One bot at a time per user, so the limit holds across accounts. NO KEY UPDATE does not
    # block the key-share lock that audit log inserts take.
    db.execute(select(User.id).where(User.id == user.id).with_for_update(key_share=True))
    account = simulated_account(db, user, account_id)
    visible_instrument(db, user, body.instrument_id)
    count = db.scalar(select(func.count()).select_from(Bot).join(PaperAccount, PaperAccount.id == Bot.account_id)
                      .where(PaperAccount.user_id == user.id))
    if count >= MAX_BOTS:
        raise HTTPException(409, f"You can have at most {MAX_BOTS} bots")
    bot = Bot(account_id=account.id, instrument_id=body.instrument_id, name=body.name, strategy=stored(body.strategy))
    db.add(bot)
    db.commit()
    return {"id": bot.id}


@router.post("/bots/{bot_id}/start")
def start(bot_id: UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _, bot = own_bot(db, user, bot_id)
    if not bot.running:
        # act only on candles that finish from now on
        bot.last_candle = bots.closed_candles(bot.instrument_id, bot.strategy["interval"], now())[-1]["time"]
        bot.running = True
        bots.note(db, bot, "Started")
        db.add(AuditLog(user_id=user.id, action="bot_start", detail=str(bot.id)))
        db.commit()
    return {"running": True}


@router.post("/bots/{bot_id}/stop")
def stop(bot_id: UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _, bot = own_bot(db, user, bot_id)
    if bot.running:
        bot.running = False
        bots.note(db, bot, "Stopped. Any holding is left open.")
        db.add(AuditLog(user_id=user.id, action="bot_stop", detail=str(bot.id)))
        db.commit()
    return {"running": False}


@router.delete("/bots/{bot_id}", status_code=204)
def delete_bot(bot_id: UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _, bot = own_bot(db, user, bot_id)
    if bot.running:
        raise HTTPException(409, "Stop the bot first")
    db.delete(bot)
    db.commit()
