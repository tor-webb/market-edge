"""Technical indicators on plain lists. A value is None until there is enough history.

Every value at position i uses candles up to i only, so backtests cannot see the future.
"""
from math import sqrt


def _roll(values, n, fn):
    out = [None] * len(values)
    for i in range(n - 1, len(values)):
        window = values[i - n + 1:i + 1]
        if None not in window:
            out[i] = fn(window)
    return out


def sma(values, n):
    return _roll(values, n, lambda w: sum(w) / n)


def wma(values, n):
    return _roll(values, n, lambda w: sum(v * (k + 1) for k, v in enumerate(w)) / (n * (n + 1) / 2))


def _smooth(values, n, alpha):
    """Exponential smoothing seeded with the simple average of the first n values."""
    out = [None] * len(values)
    start = next((i for i, v in enumerate(values) if v is not None), len(values))
    if len(values) - start < n:
        return out
    previous = sum(values[start:start + n]) / n
    out[start + n - 1] = previous
    for i in range(start + n, len(values)):
        previous += alpha * (values[i] - previous)
        out[i] = previous
    return out


def ema(values, n):
    return _smooth(values, n, 2 / (n + 1))


def wilder(values, n):
    return _smooth(values, n, 1 / n)


def _combine(fn, *series):
    return [None if None in row else fn(*row) for row in zip(*series)]


def rsi(close, n=14):
    change = [None] + [b - a for a, b in zip(close, close[1:])]
    gain = wilder([None if c is None else max(c, 0) for c in change], n)
    loss = wilder([None if c is None else max(-c, 0) for c in change], n)
    return _combine(lambda g, d: 100.0 if d == 0 and g > 0 else 50.0 if d == 0 else 100 - 100 / (1 + g / d), gain, loss)


def macd(close, fast=12, slow=26, signal=9):
    line = _combine(lambda a, b: a - b, ema(close, fast), ema(close, slow))
    sig = ema(line, signal)
    return line, sig, _combine(lambda a, b: a - b, line, sig)


def bollinger(close, n=20, width=2):
    middle = sma(close, n)
    deviation = _roll(close, n, lambda w: sqrt(sum((v - sum(w) / n) ** 2 for v in w) / n))
    return (_combine(lambda m, d: m + width * d, middle, deviation), middle,
            _combine(lambda m, d: m - width * d, middle, deviation))


def true_range(high, low, close):
    return [high[0] - low[0]] + [max(high[i] - low[i], abs(high[i] - close[i - 1]), abs(low[i] - close[i - 1]))
                                 for i in range(1, len(close))]


def atr(high, low, close, n=14):
    return wilder(true_range(high, low, close), n)


def adx(high, low, close, n=14):
    plus, minus = [None], [None]
    for i in range(1, len(close)):
        up, down = high[i] - high[i - 1], low[i - 1] - low[i]
        plus.append(up if up > down and up > 0 else 0)
        minus.append(down if down > up and down > 0 else 0)
    tr = wilder([None] + true_range(high, low, close)[1:], n)
    pdi = _combine(lambda p, t: 100 * p / t if t else 0, wilder(plus, n), tr)
    mdi = _combine(lambda m, t: 100 * m / t if t else 0, wilder(minus, n), tr)
    dx = _combine(lambda p, m: 100 * abs(p - m) / (p + m) if p + m else 0, pdi, mdi)
    return wilder(dx, n), pdi, mdi


def stochastic(high, low, close, n=14, d=3):
    top, bottom = _roll(high, n, max), _roll(low, n, min)
    k = _combine(lambda c, h, l: 100 * (c - l) / (h - l) if h != l else 50.0, close, top, bottom)
    return k, sma(k, d)


def cci(high, low, close, n=20):
    typical = [(h + l + c) / 3 for h, l, c in zip(high, low, close)]

    def one(w):
        mean = sum(w) / n
        spread = sum(abs(v - mean) for v in w) / n
        return (w[-1] - mean) / (0.015 * spread) if spread else 0.0

    return _roll(typical, n, one)


def obv(close, volume):
    out = [0]
    for i in range(1, len(close)):
        out.append(out[-1] + (volume[i] if close[i] > close[i - 1] else -volume[i] if close[i] < close[i - 1] else 0))
    return out


def roc(close, n=12):
    return [None if i < n else 100 * (close[i] - close[i - n]) / close[i - n] for i in range(len(close))]


def vwap(high, low, close, volume, n=20):
    """Rolling volume-weighted average price over n candles."""
    traded = [(h + l + c) / 3 * v for h, l, c, v in zip(high, low, close, volume)]
    return _combine(lambda a, b: a / b if b else None, _roll(traded, n, sum), _roll(volume, n, sum))


# Wilder: the stop is limited by the prior two candles before testing for a reversal.
def psar(high, low, step=0.02, maximum=0.2):
    out = [None] * len(high)
    if len(high) < 2:
        return out
    rising = high[1] + low[1] >= high[0] + low[0]
    stop = low[0] if rising else high[0]
    extreme = high[1] if rising else low[1]
    factor = step
    out[1] = stop
    for i in range(2, len(high)):
        stop += factor * (extreme - stop)
        # the stop may not move inside the previous two candles
        stop = min(stop, low[i - 1], low[i - 2]) if rising else max(stop, high[i - 1], high[i - 2])
        if (rising and low[i] < stop) or (not rising and high[i] > stop):
            rising = not rising
            stop, extreme, factor = extreme, high[i] if rising else low[i], step
        elif (rising and high[i] > extreme) or (not rising and low[i] < extreme):
            extreme = high[i] if rising else low[i]
            factor = min(factor + step, maximum)
        out[i] = stop
    return out


def ichimoku(high, low, close):
    """Spans are returned unshifted-in-time for position i: the cloud drawn at i came from i-26."""
    def middle(n):
        return _combine(lambda h, l: (h + l) / 2, _roll(high, n, max), _roll(low, n, min))

    tenkan, kijun, long = middle(9), middle(26), middle(52)
    span_a = _combine(lambda a, b: (a + b) / 2, tenkan, kijun)
    shift = lambda s: [None] * 26 + s[:-26] if len(s) > 26 else [None] * len(s)
    return tenkan, kijun, shift(span_a), shift(long)


# name -> default period (None: no period to configure)
PERIODS = {"price": None, "sma": 20, "ema": 20, "wma": 20, "vwap": 20, "rsi": 14, "macd": None,
           "macd_signal": None, "macd_histogram": None, "bb_upper": 20, "bb_middle": 20, "bb_lower": 20,
           "atr": 14, "adx": 14, "stoch_k": 14, "stoch_d": 14, "cci": 20, "obv": None, "roc": 12,
           "psar": None, "tenkan": None, "kijun": None, "senkou_a": None, "senkou_b": None,
           "volume": None, "volume_sma": 20}


def series(name: str, candles: list[dict], period: int | None = None) -> list:
    n = period or PERIODS[name]
    h, l, c, v = ([x[k] for x in candles] for k in ("high", "low", "close", "volume"))
    if name == "price":
        return c
    if name == "volume":
        return v
    if name in ("sma", "ema", "wma"):
        return {"sma": sma, "ema": ema, "wma": wma}[name](c, n)
    if name == "volume_sma":
        return sma(v, n)
    if name == "vwap":
        return vwap(h, l, c, v, n)
    if name == "rsi":
        return rsi(c, n)
    if name.startswith("macd"):
        return macd(c)[["macd", "macd_signal", "macd_histogram"].index(name)]
    if name.startswith("bb_"):
        return bollinger(c, n)[["bb_upper", "bb_middle", "bb_lower"].index(name)]
    if name == "atr":
        return atr(h, l, c, n)
    if name == "adx":
        return adx(h, l, c, n)[0]
    if name.startswith("stoch"):
        return stochastic(h, l, c, n)[name == "stoch_d"]
    if name == "cci":
        return cci(h, l, c, n)
    if name == "obv":
        return obv(c, v)
    if name == "roc":
        return roc(c, n)
    if name == "psar":
        return psar(h, l)
    return ichimoku(h, l, c)[["tenkan", "kijun", "senkou_a", "senkou_b"].index(name)]
