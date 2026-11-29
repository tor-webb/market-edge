// Names must match the API. A null period means the setting is fixed.
export const OPERANDS: [name: string, label: string, period: number | null][] = [
  ["price", "Price (close)", null], ["sma", "Simple average (SMA)", 20], ["ema", "Exponential average (EMA)", 20],
  ["wma", "Weighted average (WMA)", 20], ["vwap", "Volume-weighted price (VWAP)", 20], ["rsi", "RSI", 14],
  ["macd", "MACD line", null], ["macd_signal", "MACD signal", null], ["macd_histogram", "MACD histogram", null],
  ["bb_upper", "Bollinger upper", 20], ["bb_middle", "Bollinger middle", 20], ["bb_lower", "Bollinger lower", 20],
  ["atr", "Average true range (ATR)", 14], ["adx", "Trend strength (ADX)", 14], ["stoch_k", "Stochastic %K", 14],
  ["stoch_d", "Stochastic %D", 14], ["cci", "CCI", 20], ["obv", "On-balance volume", null],
  ["roc", "Rate of change %", 12], ["psar", "Parabolic SAR", null], ["tenkan", "Ichimoku conversion line", null],
  ["kijun", "Ichimoku base line", null], ["senkou_a", "Ichimoku span A", null], ["senkou_b", "Ichimoku span B", null],
  ["volume", "Volume", null], ["volume_sma", "Average volume", 20],
];
