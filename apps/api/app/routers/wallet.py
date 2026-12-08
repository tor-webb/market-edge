from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import futures, trading, wallet
from ..config import settings
from ..db import get_db
from ..models import AuditLog, Instrument, PaperAccount, Stake, Token, Transfer, User, now
from ..security import current_user, throttle
from .paper import own_account, text

router = APIRouter(prefix="/wallet", tags=["demo wallets, tokens and staking"])

MAX_TOKENS = 5
MAX_STAKES = 20
MAX_ASSETS = 50  # most different assets one wallet can hold through incoming transfers
# Symbols that could be mistaken for real money or well known coins
RESERVED = {"MEDGE", "USDT", "USDC", "BUSD", "TUSD", "EURC", "DOGE", "SHIB", "AVAX", "LINK", "PEPE", "TRON",
            "MATIC", "ATOM", "WBTC", "WETH", "STETH", "CASH", "USD0", "PYUSD", "FDUSD"}


def amount_field():
    return Field(gt=0, max_digits=21, decimal_places=8)


def not_suspended():
    if settings.trading_suspended:
        raise HTTPException(409, "Trading is suspended")


def token_dict(token: Token, user: User):
    return {"symbol": token.symbol, "name": token.name, "supply": text(token.supply),
            "staking_rate": text(token.staking_rate), "mine": token.creator_id == user.id,
            "platform": token.creator_id is None,
            "created_at": token.created_at}


@router.get("/mode")
def mode(user: User = Depends(current_user)):
    return {"demo": True, "real_enabled": settings.real_mode_enabled and False,  # no real provider exists in this code
            "demo_start_usd": str(wallet.STARTING_USD)}


@router.get("/tokens")
def tokens(user: User = Depends(current_user), db: Session = Depends(get_db)):
    found = db.scalars(select(Token).order_by(Token.created_at.desc()).limit(100))
    return {"demo": True, "usd_staking_rate": str(wallet.USD_STAKING_RATE),
            "tokens": [token_dict(t, user) for t in found]}


@router.get("/{account_id}")
def overview(account_id: UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    account = own_account(db, user, account_id)
    futures.check(db, account)
    cash = trading.balances(db, account.id)
    staked = trading.balances(db, account.id, "staked")
    rates = dict(db.execute(select(Token.symbol, Token.staking_rate).where(Token.symbol.in_(set(cash) | set(staked)))).all())
    rates["USD"] = wallet.USD_STAKING_RATE
    assets = [{"asset": a, "staking_rate": text(rates.get(a, Decimal("0"))), "balance": text(cash.get(a, Decimal("0"))), "free": text(wallet.free(db, account, a)),
               "staked": text(staked.get(a, Decimal("0")))} for a in sorted(set(cash) | set(staked))]
    stakes = db.scalars(select(Stake).where(Stake.account_id == account.id)
                        .order_by((Stake.status != "open"), Stake.created_at.desc()).limit(50))
    moves = db.scalars(select(Transfer).where(or_(Transfer.from_account_id == account.id,
                                                  Transfer.to_account_id == account.id))
                       .order_by(Transfer.created_at.desc()).limit(50))
    result = {
        "demo": True, "address": wallet.address(account.id), "assets": assets,
        "stakes": [{"id": s.id, "asset": s.asset, "amount": text(s.amount), "rate": text(s.rate),
                    "status": s.status, "reward": text(wallet.reward(s) if s.status == "open" else s.reward),
                    "since": s.created_at} for s in stakes],
        "transfers": [{"at": t.created_at, "asset": t.asset, "amount": text(t.amount), "note": t.note,
                       "direction": "out" if t.from_account_id == account.id else "in",
                       "other": wallet.address(t.to_account_id if t.from_account_id == account.id
                                               else t.from_account_id)} for t in moves],
    }
    db.commit()
    return result


class Send(BaseModel):
    to_address: str = Field(max_length=60)
    asset: str = Field(pattern="^[A-Z][A-Z0-9]{2,7}$")
    amount: Decimal = amount_field()
    note: str = Field(default="", max_length=100)
    idempotency_key: str = Field(min_length=8, max_length=64)


@router.post("/{account_id}/transfer", status_code=201)
def transfer(account_id: UUID, body: Send, user: User = Depends(current_user), db: Session = Depends(get_db)):
    mine = db.get(PaperAccount, account_id)
    if not mine or mine.user_id != user.id:
        raise HTTPException(404, "Wallet not found")
    target = wallet.account_from_address(body.to_address)
    if target == account_id:
        raise HTTPException(422, "Choose a different wallet to send to")
    if not target or not db.get(PaperAccount, target):
        raise HTTPException(404, "No wallet has that address")
    throttle(f"transfer:{user.id}", limit=30, window=60)
    # Always lock in the same order, so two opposite transfers cannot deadlock
    for item in sorted((account_id, target)):
        trading.lock_account(db, item)
    existing = db.scalars(select(Transfer).where(Transfer.from_account_id == account_id,
                                                 Transfer.idempotency_key == body.idempotency_key)).first()
    if existing:
        if (existing.to_account_id, existing.asset, existing.amount) != (target, body.asset, body.amount):
            raise HTTPException(409, "That idempotency key was used for a different transfer")
        return {"id": existing.id}
    not_suspended()
    futures.check(db, mine)
    known = {"USD"} | set(db.scalars(select(Token.symbol).where(Token.symbol == body.asset)))
    if body.asset not in known:
        raise HTTPException(409, "Only USD and demo tokens can be sent")
    theirs = trading.balances(db, target)
    if body.asset not in theirs and len(theirs) >= MAX_ASSETS:
        raise HTTPException(409, "That wallet cannot hold another asset")
    if body.amount > wallet.free(db, mine, body.asset):
        db.commit()
        raise HTTPException(409, f"Not enough free {body.asset}")
    own = target in {a for a in db.scalars(select(PaperAccount.id).where(PaperAccount.user_id == user.id))}
    record = Transfer(from_account_id=account_id, to_account_id=target, asset=body.asset,
                      amount=body.amount, note=body.note if own else "",  # no free text into other people's wallets
                      idempotency_key=body.idempotency_key)
    db.add(record)
    trading.post(db, account_id, "transfer_out", f"Sent {body.amount:f} {body.asset}", body.asset,
                 {"cash": -body.amount, "transfer": body.amount})
    trading.post(db, target, "transfer_in", f"Received {body.amount:f} {body.asset}", body.asset,
                 {"cash": body.amount, "transfer": -body.amount})
    db.add(AuditLog(user_id=user.id, action="demo_transfer", detail=str(record.id)))
    db.commit()
    return {"id": record.id}


class Launch(BaseModel):
    symbol: str = Field(pattern="^[A-Z][A-Z0-9]{3,7}$")  # 4+ characters: never a currency code
    name: str = Field(min_length=2, max_length=40)
    supply: int = Field(ge=1, le=1_000_000_000_000)
    staking_percent: Decimal = Field(default=Decimal("0"), ge=0, le=20, max_digits=4, decimal_places=2)


@router.post("/{account_id}/tokens", status_code=201)
def launch(account_id: UUID, body: Launch, user: User = Depends(current_user), db: Session = Depends(get_db)):
    not_suspended()
    wallet.lock_user(db, user.id)
    account = own_account(db, user, account_id)
    if body.symbol in RESERVED or db.scalars(select(Instrument.id).where(
            Instrument.symbol == body.symbol, Instrument.owner_id.is_(None))).first():
        raise HTTPException(409, "That symbol belongs to a real or listed asset. Choose another")
    if db.scalars(select(Token.id).where(Token.symbol == body.symbol)).first():
        raise HTTPException(409, "That symbol is taken")
    if len(db.scalars(select(Token.id).where(Token.creator_id == user.id)).all()) >= MAX_TOKENS:
        raise HTTPException(409, f"You can launch at most {MAX_TOKENS} demo tokens")
    supply = Decimal(body.supply)
    token = Token(symbol=body.symbol, name=body.name, supply=supply,
                  staking_rate=body.staking_percent / 100, creator_id=user.id)
    db.add(token)
    try:
        db.flush()
    except IntegrityError:
        raise HTTPException(409, "That symbol is taken")
    trading.post(db, account.id, "token_launch", f"Launched demo token {token.symbol}", token.symbol,
                 {"cash": supply, "issued": -supply})
    db.add(AuditLog(user_id=user.id, action="demo_token_launch", detail=token.symbol))
    db.commit()
    return token_dict(token, user)


class StakeIn(BaseModel):
    asset: str = Field(pattern="^[A-Z][A-Z0-9]{2,7}$")
    amount: Decimal = amount_field()
    idempotency_key: str = Field(min_length=8, max_length=64)


@router.post("/{account_id}/stakes", status_code=201)
def stake(account_id: UUID, body: StakeIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    account = own_account(db, user, account_id)
    existing = db.scalars(select(Stake).where(Stake.account_id == account.id,
                                              Stake.idempotency_key == body.idempotency_key)).first()
    if existing:
        if (existing.asset, existing.amount) != (body.asset, body.amount):
            raise HTTPException(409, "That idempotency key was used for a different stake")
        return {"id": existing.id}
    not_suspended()
    if body.asset == "USD":
        rate = wallet.USD_STAKING_RATE
    else:
        token = db.scalars(select(Token).where(Token.symbol == body.asset)).first()
        if not token or not token.staking_rate:
            raise HTTPException(409, f"{body.asset} cannot be staked")
        rate = token.staking_rate
    if len(db.scalars(select(Stake.id).where(Stake.account_id == account.id, Stake.status == "open")).all()) >= MAX_STAKES:
        raise HTTPException(409, f"At most {MAX_STAKES} stakes can be open in one wallet")
    futures.check(db, account)
    if body.amount > wallet.free(db, account, body.asset):
        db.commit()
        raise HTTPException(409, f"Not enough free {body.asset}")
    record = Stake(account_id=account.id, asset=body.asset, amount=body.amount, rate=rate,
                   idempotency_key=body.idempotency_key)
    db.add(record)
    trading.post(db, account.id, "stake", f"Staked {body.amount:f} {body.asset}", body.asset,
                 {"cash": -body.amount, "staked": body.amount})
    db.add(AuditLog(user_id=user.id, action="demo_stake", detail=str(record.id)))
    db.commit()
    return {"id": record.id}


@router.post("/{account_id}/stakes/{stake_id}/unstake")
def unstake(account_id: UUID, stake_id: UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    account = own_account(db, user, account_id)
    record = db.get(Stake, stake_id)
    if not record or record.account_id != account.id:
        raise HTTPException(404, "Stake not found")
    if record.status != "open":
        raise HTTPException(409, "Already unstaked")
    not_suspended()
    earned = wallet.reward(record)
    trading.post(db, account.id, "unstake", f"Unstaked {record.amount.normalize():f} {record.asset}", record.asset,
                 {"cash": record.amount + earned, "staked": -record.amount, "issued": -earned})
    record.status, record.reward, record.closed_at = "closed", earned, now()
    db.add(AuditLog(user_id=user.id, action="demo_unstake", detail=str(record.id)))
    db.commit()
    return {"reward": text(earned)}
