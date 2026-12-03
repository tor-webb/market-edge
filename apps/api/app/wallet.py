"""Demo wallets. A wallet is a paper account; balances live in the same double-entry ledger.

Everything here is a record in this application's database. It is not a blockchain, and
nothing has any value.
"""
from decimal import ROUND_DOWN, Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import trading
from .models import PaperAccount, Stake, User, now

STARTING_USD = Decimal("10000")
PLATFORM_TOKEN, WELCOME_TOKENS = "MEDGE", Decimal("100")  # demo only, minted as granted
USD_STAKING_RATE = Decimal("0.05")  # invented for practice
MAX_ACCOUNTS = 10


def lock_user(db: Session, user_id):
    """Serialises per-user limits. NO KEY UPDATE does not block audit log inserts."""
    db.execute(select(User.id).where(User.id == user_id).with_for_update(key_share=True))


def ensure_demo(db: Session, user_id):
    """A user with no account gets one demo wallet holding 10,000 virtual USD."""
    mine = select(PaperAccount.id).where(PaperAccount.user_id == user_id).limit(1)
    if db.scalars(mine).first():
        return
    lock_user(db, user_id)
    if not db.scalars(mine).first():
        account = PaperAccount(user_id=user_id, name="Demo", price_source="simulated")
        db.add(account)
        db.flush()
        trading.post(db, account.id, "virtual_funds", "Demo starting balance", "USD",
                     {"cash": STARTING_USD, "capital": -STARTING_USD})
        trading.post(db, account.id, "token_grant", "Demo welcome grant", PLATFORM_TOKEN,
                     {"cash": WELCOME_TOKENS, "issued": -WELCOME_TOKENS})
    db.commit()


def address(account_id) -> str:
    return f"ME-DEMO-{account_id.hex}"


def account_from_address(text: str) -> UUID | None:
    text = text.strip()
    if not text.upper().startswith("ME-DEMO-"):
        return None
    try:
        return UUID(hex=text[8:])
    except ValueError:
        return None


def free(db: Session, account: PaperAccount, asset: str) -> Decimal:
    """What can be sent or staked: not reserved for orders or futures."""
    return (trading.balances(db, account.id).get(asset, Decimal("0"))
            - trading.reserved_cash(db, account, asset))


def reward(stake: Stake) -> Decimal:
    seconds = Decimal(int((now() - stake.created_at).total_seconds()))
    return (stake.amount * stake.rate * seconds / (365 * 86400)).quantize(
        Decimal("0.00000001"), rounding=ROUND_DOWN)
