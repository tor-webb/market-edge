"""Background checks: bots, waiting simulated orders and futures. Run: python -m app.worker"""
import logging
import time

from sqlalchemy import select

from . import bots, futures, trading
from .db import SessionLocal
from .models import Bot, FuturesPosition, Order, PaperAccount

log = logging.getLogger("market-edge.worker")


def accounts_with_work(db) -> list:
    ids = set(db.scalars(select(Bot.account_id).where(Bot.running)))
    ids |= set(db.scalars(select(FuturesPosition.account_id).where(FuturesPosition.status == "open")))
    ids |= set(db.scalars(select(Order.account_id).join(PaperAccount, PaperAccount.id == Order.account_id)
                          .where(Order.status == "open", PaperAccount.price_source == "simulated")))
    return sorted(ids)


def process(account_id):
    """One account, one transaction, under the same lock the API uses."""
    with SessionLocal() as db:
        account = trading.lock_account(db, account_id)
        futures.check(db, account)
        trading.run_simulated(db, account)
        running = db.scalars(select(Bot).where(Bot.account_id == account.id, Bot.running)
                             .order_by(Bot.created_at).execution_options(populate_existing=True)).all()
        for bot in running:
            try:
                with db.begin_nested():
                    bots.step(db, account, bot)
            except Exception:  # shut the failing bot down rather than let it carry on
                log.exception("bot %s failed", bot.id)
                db.refresh(bot)
                bot.running = False
                bots.note(db, bot, "Stopped after a system error. Any holding is left open.")
        db.commit()


def run_once():
    with SessionLocal() as db:
        ids = accounts_with_work(db)
    for account_id in ids:
        try:
            process(account_id)
        except Exception:  # one broken account must not stop the others
            log.exception("check failed for account %s", account_id)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    log.info("worker started")
    while True:
        try:
            run_once()
        except Exception:
            log.exception("worker pass failed")
        time.sleep(30)
