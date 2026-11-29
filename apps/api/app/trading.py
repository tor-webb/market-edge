"""Paper trading engine. Long only, fully funded: no leverage, margin or short selling.

Every function that changes money or positions expects the caller to hold the
account row lock (see lock_account), so concurrent orders cannot spend cash twice.
"""
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import futures, simulator
from .config import settings
from .models import (FuturesPosition, Instrument, LedgerEntry, LedgerTransaction, Order, PaperAccount,
                     Position, Price, now)

ZERO = Decimal("0")


def money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.00000001"), rounding=ROUND_HALF_UP)


def lock_account(db: Session, account_id) -> PaperAccount:
    return db.execute(select(PaperAccount).where(PaperAccount.id == account_id)
                      .with_for_update()).scalar_one()


def post(db: Session, account_id, kind: str, memo: str, currency: str, lines: dict[str, Decimal]):
    if sum(lines.values(), ZERO) != ZERO:
        raise ValueError("unbalanced ledger transaction")
    tx = LedgerTransaction(account_id=account_id, kind=kind, memo=memo)
    db.add(tx)
    db.flush()
    db.add_all(LedgerEntry(transaction_id=tx.id, ledger_account=name, currency=currency, amount=amount)
               for name, amount in lines.items() if amount != ZERO)
    db.flush()


def balances(db: Session, account_id, ledger_account: str = "cash") -> dict[str, Decimal]:
    rows = db.execute(
        select(LedgerEntry.currency, func.sum(LedgerEntry.amount))
        .join(LedgerTransaction, LedgerTransaction.id == LedgerEntry.transaction_id)
        .where(LedgerTransaction.account_id == account_id, LedgerEntry.ledger_account == ledger_account)
        .group_by(LedgerEntry.currency))
    return {currency: total for currency, total in rows}


def open_orders(db: Session, account_id) -> list[Order]:
    return list(db.scalars(select(Order).where(Order.account_id == account_id, Order.status == "open")))


def reservation(account: PaperAccount, order: Order, instrument: Instrument) -> Decimal:
    """Cash set aside for a waiting buy order."""
    price = order.trigger_price
    if order.order_type == "stop":
        price = price * (1 + account.slippage_rate)
    gross = money(order.quantity * price * instrument.price_multiplier)
    return gross + money(gross * account.commission_rate)


def reserved_cash(db: Session, account: PaperAccount, currency: str, exclude=None) -> Decimal:
    total = futures.held(db, account, currency)
    for order in open_orders(db, account.id):
        instrument = db.get(Instrument, order.instrument_id)
        if order.id != exclude and order.side == "buy" and instrument.currency == currency:
            total += reservation(account, order, instrument)
    return total


def available_quantity(db: Session, account_id, instrument_id, exclude=None) -> Decimal:
    position = db.get(Position, (account_id, instrument_id))
    held = position.quantity if position else ZERO
    committed = sum((o.quantity for o in open_orders(db, account_id)
                     if o.side == "sell" and o.instrument_id == instrument_id and o.id != exclude), ZERO)
    return held - committed


def latest_price(db: Session, user_id, instrument_id) -> Price | None:
    return db.scalars(select(Price).where(Price.user_id == user_id, Price.instrument_id == instrument_id)
                      .order_by(Price.created_at.desc()).limit(1)).first()


def fresh_price(db: Session, user_id, instrument_id) -> Decimal | None:
    price = latest_price(db, user_id, instrument_id)
    if price and price.created_at >= now() - timedelta(hours=settings.price_max_age_hours):
        return price.price
    return None


def price_for(db: Session, account: PaperAccount, instrument_id) -> Decimal | None:
    """The price this account trades on: invented by the simulator, or typed in by the user."""
    if account.price_source == "simulated":
        return simulator.price(instrument_id, now())
    return fresh_price(db, account.user_id, instrument_id)


def run_simulated(db: Session, account: PaperAccount):
    """Check waiting orders against the simulated price right now. Moves between checks are missed."""
    if account.price_source != "simulated":
        return
    for order in sorted(open_orders(db, account.id), key=lambda o: o.created_at):
        try_fill(db, account, order, simulator.price(order.instrument_id, now()))
        db.flush()


def triggers(order: Order, price: Decimal) -> bool:
    if order.order_type == "market":
        return True
    if order.order_type == "limit":
        return price <= order.trigger_price if order.side == "buy" else price >= order.trigger_price
    return price >= order.trigger_price if order.side == "buy" else price <= order.trigger_price


def reject(order: Order, reason: str):
    order.status, order.reason = "rejected", reason


def try_fill(db: Session, account: PaperAccount, order: Order, price: Decimal):
    if settings.trading_suspended or not triggers(order, price):
        return
    instrument = db.get(Instrument, order.instrument_id)
    buy = order.side == "buy"
    if order.order_type != "limit":  # limits never fill worse than their price
        price = money(price * (1 + account.slippage_rate if buy else 1 - account.slippage_rate))
    gross = money(order.quantity * price * instrument.price_multiplier)
    fee = money(gross * account.commission_rate)
    currency = instrument.currency
    if gross <= ZERO:
        return reject(order, "Order value is too small")
    position = db.get(Position, (account.id, instrument.id))
    memo = f"{order.side} {order.quantity.normalize():f} {instrument.symbol}"
    if buy:
        cash = balances(db, account.id).get(currency, ZERO)
        free = cash - reserved_cash(db, account, currency, exclude=order.id)
        if gross + fee > free:
            return reject(order, f"Not enough {currency} virtual cash")
        post(db, account.id, "trade", memo, currency,
             {"cash": -(gross + fee), "position": gross, "fees": fee})
        if position is None:
            position = Position(account_id=account.id, instrument_id=instrument.id, quantity=ZERO, cost=ZERO)
            db.add(position)
        position.quantity += order.quantity
        position.cost += gross
    else:
        if order.quantity > available_quantity(db, account.id, instrument.id, exclude=order.id):
            return reject(order, "Not enough holdings to sell (short selling is not supported)")
        cost = position.cost if order.quantity == position.quantity else money(
            position.cost * order.quantity / position.quantity)
        # selling adds cash, so only block it if the fee is bigger than what it brings in
        if gross < fee and balances(db, account.id).get(currency, ZERO) + gross - fee < reserved_cash(db, account, currency):
            return reject(order, f"Fee would leave too little {currency} for waiting orders")
        post(db, account.id, "trade", memo, currency,
             {"cash": gross - fee, "position": -cost, "fees": fee, "realised_pnl": cost - gross})
        position.quantity -= order.quantity
        position.cost -= cost
        if position.quantity == ZERO:
            db.delete(position)
    order.status, order.fill_price, order.fee, order.filled_at = "filled", price, fee, now()
    db.flush()


MAX_OPEN_ORDERS = 50


def place(db: Session, account: PaperAccount, instrument: Instrument, order: Order):
    futures.check(db, account)  # settle expired or used-up futures before judging free cash
    price = price_for(db, account, instrument.id)
    order.status = "open"
    if settings.trading_suspended:
        reject(order, "Trading is suspended")
    elif order.order_type != "market" and len(open_orders(db, account.id)) >= MAX_OPEN_ORDERS:
        reject(order, f"At most {MAX_OPEN_ORDERS} orders can wait on one account")
    elif order.order_type == "market" and price is None:
        reject(order, f"Record a price from the last {settings.price_max_age_hours} hours first")
    elif order.side == "sell" and order.quantity > available_quantity(db, account.id, instrument.id):
        reject(order, "Not enough holdings to sell (short selling is not supported)")
    elif order.side == "buy" and order.order_type != "market" and (
            reservation(account, order, instrument) >
            balances(db, account.id).get(instrument.currency, ZERO)
            - reserved_cash(db, account, instrument.currency)):
        reject(order, f"Not enough {instrument.currency} virtual cash")
    db.add(order)
    db.flush()
    if order.status == "open" and price is not None:
        try_fill(db, account, order, price)
    # A market order never waits
    if order.order_type == "market" and order.status == "open":
        reject(order, "Could not fill")


def evaluate(db: Session, user_id, instrument_id, price: Decimal):
    """Run the user's waiting orders against a newly recorded price, oldest first."""
    accounts = db.scalars(select(PaperAccount).where(PaperAccount.user_id == user_id,
                                                     PaperAccount.price_source == "manual")
                          .order_by(PaperAccount.id)).all()
    for item in accounts:
        account = lock_account(db, item.id)
        waiting = db.scalars(select(Order).where(
            Order.account_id == account.id, Order.instrument_id == instrument_id,
            Order.status == "open").order_by(Order.created_at)
            .execution_options(populate_existing=True)).all()
        for order in waiting:
            try_fill(db, account, order, price)
            db.flush()
