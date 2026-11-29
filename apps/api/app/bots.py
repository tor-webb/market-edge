"""Rule-based bots on simulated prices and virtual money, and their backtest.

A bot buys when its entry rule is true and sells when its exit rule, stop loss or take profit
is hit. Long only. Rules are judged on finished candles, once per candle.
"""
import logging
from datetime import datetime, timezone
from decimal import Decimal
from math import sqrt

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import indicators, simulator, trading
from .config import settings
from .models import Bot, BotLog, Instrument, Order, PaperAccount, Position, now

log = logging.getLogger("market-edge.bots")
HISTORY = 300  # candles used to judge a rule


def _values(operand: dict, candles) -> list:
    if "value" in operand:
        return [operand["value"]] * len(candles)
    return indicators.series(operand["indicator"], candles, operand.get("period"))


def signals(rule: dict, candles: list[dict]) -> list[bool]:
    """Whether the rule is true at each candle, using only that candle and earlier ones."""
    a, b = _values(rule["left"], candles), _values(rule["right"], candles)
    out = []
    for i in range(len(candles)):
        known = a[i] is not None and b[i] is not None
        if rule["op"] in (">", "<"):
            out.append(known and (a[i] > b[i] if rule["op"] == ">" else a[i] < b[i]))
            continue
        before = i > 0 and a[i - 1] is not None and b[i - 1] is not None
        up = rule["op"] == "crosses_above"
        out.append(known and before and ((a[i - 1] <= b[i - 1] and a[i] > b[i]) if up
                                          else (a[i - 1] >= b[i - 1] and a[i] < b[i])))
    return out


def _exit_level(strategy: dict, entry: float, price: float) -> str | None:
    if strategy.get("stop_loss_pct") and price <= entry * (1 - strategy["stop_loss_pct"] / 100):
        return "stop loss"
    if strategy.get("take_profit_pct") and price >= entry * (1 + strategy["take_profit_pct"] / 100):
        return "take profit"
    return None


def backtest(strategy: dict, candles: list[dict], capital: float, commission: float, slippage: float,
             entry_signal: list[bool] | None = None, exit_signal: list[bool] | None = None,
             multiplier: float = 1.0) -> dict:
    """Signals on a candle's close are filled at the NEXT candle's open. Where one candle
    touches both stop loss and take profit, the stop is assumed to have come first."""
    entry_signal = entry_signal if entry_signal is not None else signals(strategy["entry"], candles)
    exit_signal = exit_signal if exit_signal is not None else signals(strategy["exit"], candles)
    quantity, stop, target = float(strategy["quantity"]), strategy.get("stop_loss_pct"), strategy.get("take_profit_pct")
    cash, held, entry, paid, trades, curve, in_market, skipped = capital, 0.0, 0.0, 0.0, [], [], 0, 0

    max_entries, max_loss = strategy.get("max_daily_trades", 10), strategy.get("max_daily_loss")
    day, entries, day_pnl, halted = None, 0, 0.0, False

    def sell(price, reason, time):
        nonlocal cash, held, day_pnl, halted
        fill = price * (1 - slippage)
        received = held * fill * multiplier * (1 - commission)
        cash += received
        day_pnl += received - paid
        halted = halted or bool(max_loss and -day_pnl >= max_loss)  # a halted bot does nothing more
        trades.append({"time": time, "entry": entry, "exit": fill, "pnl": received - paid, "reason": reason})
        held = 0.0

    for i in range(1, len(candles)):
        c = candles[i]
        if c["time"] // 86400 != day:
            day, entries, day_pnl = c["time"] // 86400, 0, 0.0
        if held and not halted and exit_signal[i - 1]:
            sell(c["open"], "exit rule", c["time"])
        elif not held and not halted and entries < max_entries and entry_signal[i - 1]:
            fill = c["open"] * (1 + slippage)
            cost = quantity * fill * multiplier * (1 + commission)
            if cost <= cash:
                cash, held, entry, paid = cash - cost, quantity, fill, cost
                entries += 1
            else:
                skipped += 1
        if held:
            in_market += 1
            if halted:
                pass
            elif stop and c["low"] <= entry * (1 - stop / 100):
                sell(min(c["open"], entry * (1 - stop / 100)), "stop loss", c["time"])
            elif target and c["high"] >= entry * (1 + target / 100):
                sell(max(c["open"], entry * (1 + target / 100)), "take profit", c["time"])
        curve.append({"time": c["time"], "equity": cash + held * multiplier * c["close"]})

    final = curve[-1]["equity"] if curve else capital
    wins = [t["pnl"] for t in trades if t["pnl"] > 0]
    losses = [t["pnl"] for t in trades if t["pnl"] <= 0]
    peak, drawdown, previous, returns = capital, 0.0, capital, []
    for point in curve:
        peak = max(peak, point["equity"])
        drawdown = max(drawdown, (peak - point["equity"]) / peak)
        returns.append(point["equity"] / previous - 1)
        previous = point["equity"]
    step = candles[1]["time"] - candles[0]["time"]
    year = 365 * 86400 / step  # the simulated market never closes
    mean = sum(returns) / len(returns) if returns else 0
    spread = sqrt(sum((r - mean) ** 2 for r in returns) / len(returns)) if returns else 0
    downside = sqrt(sum(min(r, 0) ** 2 for r in returns) / len(returns)) if returns else 0
    return {
        "net_return_pct": (final / capital - 1) * 100,
        "buy_and_hold_pct": (candles[-1]["close"] / candles[0]["open"] - 1) * 100,
        "stopped_by_loss_limit": halted, "trades": len(trades), "skipped_for_cash": skipped, "still_holding": held > 0,
        "win_rate_pct": len(wins) / len(trades) * 100 if trades else None,
        "profit_factor": sum(wins) / -sum(losses) if sum(losses) < 0 else None,
        "average_win": sum(wins) / len(wins) if wins else None,
        "average_loss": sum(losses) / len(losses) if losses else None,
        "max_drawdown_pct": drawdown * 100,
        "sharpe": mean / spread * sqrt(year) if spread else None,
        "sortino": mean / downside * sqrt(year) if downside else None,
        "exposure_pct": in_market / max(len(candles) - 1, 1) * 100,
        "equity": curve, "last_trades": trades[-20:],
    }


def note(db: Session, bot: Bot, message: str):
    db.add(BotLog(bot_id=bot.id, message=message[:300]))
    db.flush()


def note_once(db: Session, bot: Bot, message: str):
    """For problems that repeat on every check."""
    last = db.scalars(select(BotLog.message).where(BotLog.bot_id == bot.id)
                      .order_by(BotLog.created_at.desc()).limit(1)).first()
    if last != message[:300]:
        note(db, bot, message)


def _trade(db: Session, account: PaperAccount, bot: Bot, side: str, quantity: Decimal, key: str, why: str) -> bool:
    """Orders go through the same checks as manual ones. True if the order filled.

    A buy is tried once per candle. A sell that was refused is tried again on the next check.
    """
    earlier = db.scalars(select(Order.status).where(
        Order.account_id == account.id, Order.idempotency_key.startswith(key))).all()
    if "filled" in earlier or (earlier and side == "buy"):
        return False
    instrument = db.get(Instrument, bot.instrument_id)
    order = Order(account_id=account.id, instrument_id=instrument.id, idempotency_key=f"{key}:{len(earlier)}",
                  side=side, order_type="market", quantity=quantity, trigger_price=None,
                  note=f"bot: {bot.name}"[:500])
    trading.place(db, account, instrument, order)
    if order.status != "filled":
        note_once(db, bot, f"{side} ({why}) {order.status}: {order.reason}")
        return False
    if side == "buy":
        bot.day_trades += 1
        bot.holding, bot.entry_price = quantity, order.fill_price
    else:
        buy_fee = bot.entry_price * quantity * instrument.price_multiplier * account.commission_rate
        bot.day_pnl += ((order.fill_price - bot.entry_price) * quantity * instrument.price_multiplier
                        - order.fee - buy_fee)
        bot.holding -= quantity
        if bot.holding <= 0:
            bot.holding, bot.entry_price = Decimal("0"), None
    note(db, bot, f"{side} {quantity.normalize():f} at {order.fill_price.normalize():f} ({why})")
    return True


def closed_candles(instrument_id, interval: str, at: datetime) -> list[dict]:
    return simulator.candles(instrument_id, at, HISTORY + 1, interval)[:-1]


def step(db: Session, account: PaperAccount, bot: Bot):
    """One check of one running bot. The caller holds the account lock."""
    if not bot.running or settings.trading_suspended:
        return
    strategy, at = bot.strategy, now()
    bot.checked_at = at
    today = at.astimezone(timezone.utc).date().isoformat()
    if bot.day != today:
        bot.day, bot.day_pnl, bot.day_trades = today, Decimal("0"), 0
    limit = strategy.get("max_daily_loss")
    if limit and -bot.day_pnl >= Decimal(str(limit)):
        bot.running = False
        return note(db, bot, "Stopped: daily loss limit reached. Any holding is left open.")
    if bot.holding:
        # the user may have sold some of it by hand
        position = db.get(Position, (account.id, bot.instrument_id))
        bot.holding = min(bot.holding, position.quantity if position else Decimal("0"))
        if not bot.holding:
            bot.entry_price = None
            note(db, bot, "Holding was sold outside the bot")
    size = simulator.INTERVALS[strategy["interval"]]
    if not bot.holding and int(at.timestamp()) // size * size - size <= bot.last_candle:
        return  # nothing new to judge
    candles = closed_candles(bot.instrument_id, strategy["interval"], at)
    latest = candles[-1]["time"]
    key = f"bot:{bot.id.hex[:20]}:{latest}"
    if bot.holding:
        current = float(simulator.price(bot.instrument_id, at))
        why = _exit_level(strategy, float(bot.entry_price), current)  # checked every time
        if not why and latest > bot.last_candle and signals(strategy["exit"], candles)[-1]:
            why = "exit rule"
        if why:
            quantity = min(bot.holding, trading.available_quantity(db, account.id, bot.instrument_id))
            if quantity <= 0:
                return note_once(db, bot, f"Cannot sell ({why}): the holding is reserved by a waiting order")
            if not _trade(db, account, bot, "sell", quantity, f"{key}:sell", why):
                return  # leave the signal in place and try again
    elif latest > bot.last_candle and signals(strategy["entry"], candles)[-1]:
        if bot.day_trades >= strategy.get("max_daily_trades", 10):
            note(db, bot, "Entry skipped: daily entry limit reached")
        else:
            _trade(db, account, bot, "buy", Decimal(str(strategy["quantity"])), f"{key}:buy", "entry rule")
    bot.last_candle = latest
    db.flush()
