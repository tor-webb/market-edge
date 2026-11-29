import logging
from datetime import timedelta
from typing import Literal

import anthropic
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import AuditLog, User, now
from ..security import current_user

router = APIRouter(prefix="/assistant", tags=["AI assistant"])
log = logging.getLogger("market-edge.assistant")

SYSTEM = """You are the Market Edge assistant, an AI inside a paper-trading and market education app \
focused on African and global markets.

Help people understand markets, instruments, order types and how to use the app.

Facts about the app: it has no real market data and no live trading. Paper accounts use either \
simulated prices (invented, unrelated to real markets) or prices the user types in. Orders are \
market, limit or stop; no leverage or short selling. Pages: Dashboard, Global Markets, Instruments, \
Charts (simulated), Watchlist, Paper Trading, Academy, Account.

You cannot see the user's account, orders or any market data, and you cannot place orders. Never \
state a current price, index level or recent news as fact. Do not recommend buying, selling or \
holding any particular investment or promise returns; explain how to think about it and suggest a \
licensed adviser. Keep answers short and in plain language. Write plain text without Markdown."""


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class Chat(BaseModel):
    messages: list[Message] = Field(min_length=1, max_length=21)

    @model_validator(mode="after")
    def alternates(self):
        expected = ["user" if i % 2 == 0 else "assistant" for i in range(len(self.messages))]
        if [m.role for m in self.messages] != expected or expected[-1] != "user":
            raise ValueError("Messages must alternate, starting and ending with the user")
        return self


def used_today(db: Session, user_id=None) -> int:
    stmt = select(func.count()).select_from(AuditLog).where(
        AuditLog.action == "ai_message", AuditLog.created_at > now() - timedelta(days=1))
    if user_id:
        stmt = stmt.where(AuditLog.user_id == user_id)
    return db.scalar(stmt)


def ask(messages: list[dict]) -> str:
    client = anthropic.Anthropic(api_key=settings.anthropic_api_key, timeout=60, max_retries=1)
    reply = client.messages.create(model=settings.ai_model, max_tokens=2000, system=SYSTEM,
                                   messages=messages)
    if reply.stop_reason == "refusal":
        return "I can't help with that."
    answer = "".join(block.text for block in reply.content if block.type == "text").strip()
    if reply.stop_reason == "max_tokens":
        answer += " …(cut off; ask me to continue)"
    return answer


@router.get("")
def status(user: User = Depends(current_user)):
    return {"configured": bool(settings.anthropic_api_key)}


@router.post("")
def chat(body: Chat, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Nothing from the user's account is sent to the model; only what they typed. Chats are not stored."""
    if not settings.anthropic_api_key:
        raise HTTPException(503, "The assistant is not configured on this server")
    # Caps are counted in the database. The total cap matters because anyone can register.
    if used_today(db, user.id) >= settings.ai_user_daily_limit:
        raise HTTPException(429, "You have reached today's message limit")
    if used_today(db) >= settings.ai_total_daily_limit:
        raise HTTPException(429, "The assistant has reached today's limit. Try again tomorrow.")
    db.add(AuditLog(user_id=user.id, action="ai_message"))
    db.commit()  # counted even if the call fails; no database lock held while waiting
    try:
        answer = ask([m.model_dump() for m in body.messages])
    except anthropic.APIError as error:
        log.error("assistant request failed: %s", type(error).__name__)
        raise HTTPException(502, "The assistant could not answer. Try again shortly.")
    return {"reply": answer or "I could not produce an answer. Try rephrasing."}
