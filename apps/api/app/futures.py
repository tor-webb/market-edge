"""Practice futures on simulated prices only. Contract terms are made up for practice and are
not those of any exchange. The futures price equals the simulated underlying price (no basis).

Callers must hold the account row lock.
"""
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import simulator
from .models import FuturesPosition, Instrument, PaperAccount, now

INITIAL_MARGIN = Decimal("0.10")  # of the contract value: 10x leverage
MAINTENANCE_MARGIN = Decimal("0.05")
CURRENCY = "USD"
# code -> (name, underlying symbol, units per contract)
CONTRACTS = {
    "GOLD": ("Gold practice future", "XAU", 10),
    "SILVER": ("Silver practice future", "XAG", 50),
    "BTC": ("Bitcoin practice future", "BTC/USD", 1),
    "EURUSD": ("Euro / US dollar practice future", "EUR/USD", 1000),
    "SPY": ("US large-company index fund practice future", "SPY", 50),
}


def _round(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.00000001"), rounding=ROUND_HALF_UP)


def expiries(at: datetime) -> list[datetime]:
    """The next two month ends (00:00 UTC on the 1st), skipping one less than a day away."""
    year, month, out = at.year, at.month, []
    while len(out) < 2:
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
        expiry = datetime(year, month, 1, tzinfo=timezone.utc)
        if (expiry - at).total_seconds() > 86400:
            out.append(expiry)
    return out


def underlying(db: Session, contract: str) -> Instrument:
    return db.scalars(select(Instrument).where(Instrument.symbol == CONTRACTS[contract][1],
                                               Instrument.owner_id.is_(None))).one()


def price(db: Session, contract: str, at: datetime) -> Decimal:
    return simulator.price(underlying(db, contract).id, at)


def open_positions(db: Session, account_id) -> list[FuturesPosition]:
    return list(db.scalars(select(FuturesPosition).where(
        FuturesPosition.account_id == account_id, FuturesPosition.status == "open")
        .order_by(FuturesPosition.opened_at)))


def profit(position: FuturesPosition, at_price: Decimal) -> Decimal:
    units = CONTRACTS[position.contract][2]
    return _round((at_price - position.entry_price) * position.signed_contracts * units)


def held(db: Session, account: PaperAccount, currency: str) -> Decimal:
    """Cash that cannot be spent: margin plus any open loss."""
    total = Decimal("0")
    if currency == CURRENCY:
        for p in open_positions(db, account.id):
            total += p.margin + max(Decimal("0"), -profit(p, price(db, p.contract, now())))
    return total


def close(db: Session, account: PaperAccount, position: FuturesPosition, at_price: Decimal, status: str):
    from . import trading  # trading imports this module

    value = at_price * abs(position.signed_contracts) * CONTRACTS[position.contract][2]
    fee, pnl = _round(value * account.commission_rate), profit(position, at_price)
    trading.post(db, account.id, "futures", f"{status} {position.contract} future", CURRENCY,
                 {"cash": pnl - fee, "fees": fee, "realised_pnl": -pnl})
    position.status, position.exit_price, position.pnl, position.closed_at = status, at_price, pnl, now()
    db.flush()


def check(db: Session, account: PaperAccount):
    """Settle expired positions and liquidate those whose margin is used up.

    Only runs when called, so a fast move can lose more than the margin posted.
    """
    for p in open_positions(db, account.id):
        if now() >= p.expiry:
            close(db, account, p, price(db, p.contract, p.expiry), "expired")
            continue
        current = price(db, p.contract, now())
        needed = _round(current * abs(p.signed_contracts) * CONTRACTS[p.contract][2] * MAINTENANCE_MARGIN)
        if p.margin + profit(p, current) <= needed:
            close(db, account, p, current, "liquidated")
