import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import JSON, DateTime, ForeignKey, Numeric, String, UniqueConstraint, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

Money = Numeric(30, 10)


def now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True), Decimal: Money}


def pk() -> Mapped[uuid.UUID]:
    return mapped_column(primary_key=True, default=uuid.uuid4)


def fk(target: str, **kw):
    return mapped_column(ForeignKey(target), index=True, **kw)


class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = pk()
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(default=now)
    email_verified_at: Mapped[datetime | None]
    totp_secret: Mapped[str | None] = mapped_column(String(255))  # encrypted
    totp_enabled: Mapped[bool] = mapped_column(default=False, server_default="false")
    totp_last_step: Mapped[int] = mapped_column(default=0, server_default="0")
    code_failures: Mapped[int] = mapped_column(default=0, server_default="0")
    code_locked_until: Mapped[datetime | None]
    is_admin: Mapped[bool] = mapped_column(default=False, server_default="false")


class UserSession(Base):
    __tablename__ = "user_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = fk("users.id")
    expires_at: Mapped[datetime]
    id: Mapped[uuid.UUID] = mapped_column(default=uuid.uuid4, unique=True)  # safe to show
    created_at: Mapped[datetime] = mapped_column(default=now, server_default=func.now())
    user_agent: Mapped[str] = mapped_column(String(200), default="", server_default="")


class EmailToken(Base):
    __tablename__ = "email_tokens"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = fk("users.id")
    purpose: Mapped[str] = mapped_column(String(10))  # verify|reset
    expires_at: Mapped[datetime]


class RecoveryCode(Base):
    __tablename__ = "recovery_codes"
    code_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = fk("users.id")


class LoginCode(Base):
    """The latest emailed sign-in code for a user."""
    __tablename__ = "login_codes"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    code_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime]
    sent_at: Mapped[datetime]
    attempts: Mapped[int] = mapped_column(default=0)


class IdentityCheck(Base):
    __tablename__ = "identity_checks"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), unique=True)
    status: Mapped[str] = mapped_column(String(10), index=True)  # pending|approved|rejected
    id_image: Mapped[bytes | None]  # encrypted JPEG
    selfie_image: Mapped[bytes | None]  # encrypted JPEG
    consent_at: Mapped[datetime]
    decided_at: Mapped[datetime | None]
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str] = mapped_column(String(200), default="")


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID | None] = fk("users.id")
    action: Mapped[str] = mapped_column(String(60))
    detail: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(default=now)


class Exchange(Base):
    __tablename__ = "exchanges"
    code: Mapped[str] = mapped_column(String(12), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    country: Mapped[str] = mapped_column(String(80))
    region: Mapped[str] = mapped_column(String(40))
    currency: Mapped[str] = mapped_column(String(3))
    timezone: Mapped[str] = mapped_column(String(50))
    data_status: Mapped[str] = mapped_column(String(30), default="not_configured")
    execution_status: Mapped[str] = mapped_column(String(30), default="unavailable")


class Instrument(Base):
    __tablename__ = "instruments"
    id: Mapped[uuid.UUID] = pk()
    asset_class: Mapped[str] = mapped_column(String(12), index=True)
    symbol: Mapped[str] = mapped_column(String(30), index=True)
    name: Mapped[str] = mapped_column(String(120))
    exchange_code: Mapped[str | None] = fk("exchanges.code")
    currency: Mapped[str] = mapped_column(String(3))
    # cash value = quantity * price * price_multiplier (bonds are quoted per 100 face)
    price_multiplier: Mapped[Decimal] = mapped_column(default=Decimal("1"))
    owner_id: Mapped[uuid.UUID | None] = fk("users.id")  # null = shared registry


class WatchlistItem(Base):
    __tablename__ = "watchlist_items"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    instrument_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("instruments.id"), primary_key=True)


class PaperAccount(Base):
    __tablename__ = "paper_accounts"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = fk("users.id")
    name: Mapped[str] = mapped_column(String(60))
    commission_rate: Mapped[Decimal] = mapped_column(default=Decimal("0"))  # fraction
    slippage_rate: Mapped[Decimal] = mapped_column(default=Decimal("0"))  # fraction
    price_source: Mapped[str] = mapped_column(String(10), default="manual", server_default="manual")
    created_at: Mapped[datetime] = mapped_column(default=now)


class LedgerTransaction(Base):
    __tablename__ = "ledger_transactions"
    id: Mapped[uuid.UUID] = pk()
    account_id: Mapped[uuid.UUID] = fk("paper_accounts.id")
    kind: Mapped[str] = mapped_column(String(20))
    memo: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(default=now)


class LedgerEntry(Base):
    __tablename__ = "ledger_entries"
    id: Mapped[uuid.UUID] = pk()
    transaction_id: Mapped[uuid.UUID] = fk("ledger_transactions.id")
    ledger_account: Mapped[str] = mapped_column(String(20))
    currency: Mapped[str] = mapped_column(String(8))  # or a demo token symbol
    amount: Mapped[Decimal]  # signed; each transaction sums to zero per currency


class Position(Base):
    __tablename__ = "positions"
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("paper_accounts.id"), primary_key=True)
    instrument_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("instruments.id"), primary_key=True)
    quantity: Mapped[Decimal]
    cost: Mapped[Decimal]


class Price(Base):
    """A price typed in by the user. Private to that user; never market data."""
    __tablename__ = "manual_prices"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = fk("users.id")
    instrument_id: Mapped[uuid.UUID] = fk("instruments.id")
    price: Mapped[Decimal]
    created_at: Mapped[datetime] = mapped_column(default=now)


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (UniqueConstraint("account_id", "idempotency_key"),)
    id: Mapped[uuid.UUID] = pk()
    account_id: Mapped[uuid.UUID] = fk("paper_accounts.id")
    instrument_id: Mapped[uuid.UUID] = fk("instruments.id")
    idempotency_key: Mapped[str] = mapped_column(String(64))
    side: Mapped[str] = mapped_column(String(4))
    order_type: Mapped[str] = mapped_column(String(6))
    quantity: Mapped[Decimal]
    trigger_price: Mapped[Decimal | None]  # limit or stop price
    status: Mapped[str] = mapped_column(String(10), index=True)  # open|filled|rejected|cancelled
    reason: Mapped[str] = mapped_column(String(200), default="")
    fill_price: Mapped[Decimal | None]
    fee: Mapped[Decimal | None]
    note: Mapped[str] = mapped_column(String(500), default="")  # trading journal
    created_at: Mapped[datetime] = mapped_column(default=now)
    filled_at: Mapped[datetime | None]


class FuturesPosition(Base):
    """A practice futures position. signed_contracts is negative for a short."""
    __tablename__ = "futures_positions"
    id: Mapped[uuid.UUID] = pk()
    account_id: Mapped[uuid.UUID] = fk("paper_accounts.id")
    contract: Mapped[str] = mapped_column(String(10))
    expiry: Mapped[datetime]
    idempotency_key: Mapped[str] = mapped_column(String(64))
    signed_contracts: Mapped[int]
    entry_price: Mapped[Decimal]
    margin: Mapped[Decimal]
    status: Mapped[str] = mapped_column(String(12), default="open", index=True)  # open|closed|liquidated|expired
    exit_price: Mapped[Decimal | None]
    pnl: Mapped[Decimal | None]
    opened_at: Mapped[datetime] = mapped_column(default=now)
    closed_at: Mapped[datetime | None]
    __table_args__ = (UniqueConstraint("account_id", "idempotency_key"),)


class Bot(Base):
    __tablename__ = "bots"
    id: Mapped[uuid.UUID] = pk()
    account_id: Mapped[uuid.UUID] = fk("paper_accounts.id")
    instrument_id: Mapped[uuid.UUID] = fk("instruments.id")
    name: Mapped[str] = mapped_column(String(60))
    strategy: Mapped[dict] = mapped_column(JSON)
    running: Mapped[bool] = mapped_column(default=False, index=True)
    holding: Mapped[Decimal] = mapped_column(default=Decimal("0"))  # bought by this bot
    entry_price: Mapped[Decimal | None]
    last_candle: Mapped[int] = mapped_column(default=0)  # start time of the last candle acted on
    day: Mapped[str] = mapped_column(String(10), default="")
    day_pnl: Mapped[Decimal] = mapped_column(default=Decimal("0"))
    day_trades: Mapped[int] = mapped_column(default=0)
    checked_at: Mapped[datetime | None]  # set by the worker, so a stopped worker is visible
    created_at: Mapped[datetime] = mapped_column(default=now)


class BotLog(Base):
    __tablename__ = "bot_logs"
    id: Mapped[uuid.UUID] = pk()
    bot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bots.id", ondelete="CASCADE"), index=True)
    message: Mapped[str] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(default=now)


class Token(Base):
    """A demo token made by a user. It exists only in this database and has no price."""
    __tablename__ = "tokens"
    id: Mapped[uuid.UUID] = pk()
    symbol: Mapped[str] = mapped_column(String(8), unique=True)
    name: Mapped[str] = mapped_column(String(40))
    supply: Mapped[Decimal]
    staking_rate: Mapped[Decimal]  # per year, as a fraction
    creator_id: Mapped[uuid.UUID | None] = fk("users.id")  # empty for the platform token
    created_at: Mapped[datetime] = mapped_column(default=now)


class Transfer(Base):
    __tablename__ = "transfers"
    id: Mapped[uuid.UUID] = pk()
    from_account_id: Mapped[uuid.UUID] = fk("paper_accounts.id")
    to_account_id: Mapped[uuid.UUID] = fk("paper_accounts.id")
    asset: Mapped[str] = mapped_column(String(8))
    amount: Mapped[Decimal]
    note: Mapped[str] = mapped_column(String(100), default="")
    idempotency_key: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(default=now)
    __table_args__ = (UniqueConstraint("from_account_id", "idempotency_key"),)


class Stake(Base):
    __tablename__ = "stakes"
    id: Mapped[uuid.UUID] = pk()
    account_id: Mapped[uuid.UUID] = fk("paper_accounts.id")
    asset: Mapped[str] = mapped_column(String(8))
    amount: Mapped[Decimal]
    rate: Mapped[Decimal]  # per year, fixed when staked
    idempotency_key: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(10), default="open")
    reward: Mapped[Decimal | None]
    created_at: Mapped[datetime] = mapped_column(default=now)
    closed_at: Mapped[datetime | None]
    __table_args__ = (UniqueConstraint("account_id", "idempotency_key"),)
