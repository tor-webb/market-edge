"use client";
import { CandlestickSeries, ColorType, createChart, HistogramSeries, LineSeries, UTCTimestamp } from "lightweight-charts";
import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { Instrument, useApi } from "@/lib/api";
import { Panel, State, Title } from "@/components/ui";
import { OrderBook } from "@/components/OrderBook";

type Candle = { time: UTCTimestamp; open: number; high: number; low: number; close: number; volume: number };
type Values = Record<string, (number | null)[]>;
type Series = { instrument: Instrument; price: string; interval: string; candles: Candle[]; indicators: Values };

const INTERVALS = [["5m", "5 minutes"], ["15m", "15 minutes"], ["30m", "30 minutes"], ["1h", "1 hour"],
  ["4h", "4 hours"], ["1d", "1 day"], ["1w", "1 week"]];
// [key, label, drawn on the price chart, lines]
const STUDIES: [string, string, boolean, string[]][] = [
  ["sma", "SMA 20", true, ["sma"]], ["ema", "EMA 20", true, ["ema"]], ["wma", "WMA 20", true, ["wma"]],
  ["vwap", "VWAP 20", true, ["vwap"]], ["bb", "Bollinger bands", true, ["bb_upper", "bb_middle", "bb_lower"]],
  ["psar", "Parabolic SAR", true, ["psar"]], ["ichimoku", "Ichimoku", true, ["tenkan", "kijun", "senkou_a", "senkou_b"]],
  ["volume", "Volume and its average", true, ["volume_sma"]],
  ["rsi", "RSI 14", false, ["rsi"]], ["macd", "MACD", false, ["macd_histogram", "macd", "macd_signal"]],
  ["atr", "ATR 14", false, ["atr"]], ["adx", "ADX 14", false, ["adx"]], ["stoch", "Stochastic", false, ["stoch_k", "stoch_d"]],
  ["cci", "CCI 20", false, ["cci"]], ["obv", "OBV", false, ["obv"]], ["roc", "Rate of change 12", false, ["roc"]],
];
const COLORS = ["#f2bd4a", "#58adff", "#b98cff", "#4fd8c8"];

function Chart({ data, chosen }: { data: Series; chosen: string[] }) {
  const box = useRef<HTMLDivElement>(null);
  const [theme, setTheme] = useState("dark");
  const panes = STUDIES.filter(([key, , onPrice]) => !onPrice && chosen.includes(key));

  useEffect(() => {
    const read = () => setTheme(document.documentElement.dataset.theme ?? "dark");
    read();
    const observer = new MutationObserver(read);
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if (!box.current) return;
    const css = getComputedStyle(document.documentElement);
    const color = (name: string) => css.getPropertyValue(name).trim();
    const long = (hex: string) => hex.length === 4 ? "#" + [...hex.slice(1)].map((c) => c + c).join("") : hex;
    const [up, down, line] = ["--up", "--down", "--line"].map((n) => long(color(n)));
    const chart = createChart(box.current, {
      autoSize: true,
      layout: { background: { type: ColorType.Solid, color: "transparent" }, textColor: color("--muted") },
      grid: { vertLines: { color: line }, horzLines: { color: line } },
      timeScale: { timeVisible: !["1d", "1w"].includes(data.interval) },
    });
    const { candles, indicators } = data;
    const quiet = { priceLineVisible: false, lastValueVisible: false };
    const points = (name: string) => candles.flatMap((c, i) => {
      const value = indicators[name]?.[i];
      return value == null ? [] : [{ time: c.time, value }];
    });
    chart.addSeries(CandlestickSeries, { upColor: up, downColor: down, wickUpColor: up, wickDownColor: down, borderVisible: false })
      .setData(candles);
    let pane = 0, n = 0;
    for (const [key, , onPrice, lines] of STUDIES) {
      if (!chosen.includes(key)) continue;
      const at = onPrice ? 0 : ++pane;
      if (key === "volume") {
        const bars = chart.addSeries(HistogramSeries, { ...quiet, priceScaleId: "volume", priceFormat: { type: "volume" } });
        bars.setData(candles.map((c) => ({ time: c.time, value: c.volume, color: (c.close >= c.open ? up : down) + "66" })));
        chart.priceScale("volume").applyOptions({ scaleMargins: { top: 0.8, bottom: 0 } });
        chart.addSeries(LineSeries, { ...quiet, priceScaleId: "volume", color: COLORS[n++ % COLORS.length], lineWidth: 1 })
          .setData(points("volume_sma"));
        continue;
      }
      for (const name of lines) {
        if (name === "macd_histogram") {
          chart.addSeries(HistogramSeries, quiet, at)
            .setData(points(name).map((p) => ({ ...p, color: (p.value >= 0 ? up : down) + "99" })));
          continue;
        }
        const dots = name === "psar";
        chart.addSeries(LineSeries, {
          ...quiet, color: COLORS[n++ % COLORS.length], lineWidth: 1,
          lineVisible: !dots, pointMarkersVisible: dots, pointMarkersRadius: 1.5,
        }, at).setData(points(name));
      }
    }
    chart.panes().forEach((p, i) => p.setStretchFactor(i ? 1 : 3));
    chart.timeScale().fitContent();
    return () => chart.remove();
  }, [data, chosen, theme]);

  return <div ref={box} className="chart" data-testid="chart" style={{ height: 440 + panes.length * 130 }} />;
}

export default function Charts() {
  const instruments = useApi<Instrument[]>("/instruments");
  const [id, setId] = useState("");
  const [interval, setInterval_] = useState("1d");
  const [count, setCount] = useState(180);
  const [chosen, setChosen] = useState<string[]>(["sma", "volume"]);
  const show = STUDIES.filter(([key]) => chosen.includes(key)).flatMap((s) => s[3]).join(",");
  const series = useApi<Series>(id ? `/simulated/${id}?interval=${interval}&count=${count}&show=${show}` : null);
  // The study list that belongs to the data on screen
  const drawn = useMemo(() => STUDIES.filter((s) => s[3].every((name) => series.data?.indicators[name])
    && chosen.includes(s[0])).map((s) => s[0]), [series.data, chosen]);

  useEffect(() => {
    if (id || !instruments.data?.length) return;
    const asked = new URLSearchParams(window.location.search).get("instrument");
    setId(instruments.data.find((i) => i.id === asked)?.id ?? instruments.data[0].id);
  }, [instruments.data, id]);

  return (
    <>
      <Title sub="Candles from 5 minutes to 1 week, with indicators">Charts</Title>
      <div className="banner">SIMULATED DATA. These prices are invented for practice. They are not the real prices of any instrument.</div>
      <Panel title={series.data ? `${series.data.instrument.symbol} · SIMULATED · ${series.data.price}` : "Chart"}>
        <div className="row">
          <label>Instrument<select value={id} onChange={(e) => setId(e.target.value)}>
            {instruments.data?.map((i) => <option key={i.id} value={i.id}>{i.symbol} · {i.name}</option>)}</select></label>
          <label>Candle<select name="interval" value={interval} onChange={(e) => setInterval_(e.target.value)}>
            {INTERVALS.map(([v, label]) => <option key={v} value={v}>{label}</option>)}</select></label>
          <label>Candles shown<select value={count} onChange={(e) => setCount(Number(e.target.value))}>
            {[60, 180, 365, 500].map((v) => <option key={v}>{v}</option>)}</select></label>
          {id && <Link className="ghost button" href={`/paper?instrument=${id}`}>Trade</Link>}
        </div>
        <div className="checks" role="group" aria-label="Indicators">
          {STUDIES.map(([key, label]) => (
            <label key={key} className="check">
              <input type="checkbox" checked={chosen.includes(key)}
                onChange={(e) => setChosen(e.target.checked ? [...chosen, key] : chosen.filter((k) => k !== key))} />{label}
            </label>
          ))}
        </div>
        <State error={instruments.error || series.error} loading={!series.data}>
          {series.data && <Chart data={series.data} chosen={drawn} />}
        </State>
        {chosen.includes("ichimoku") && <p className="muted">Ichimoku shows the conversion and base lines and both spans as they apply to each candle. The shaded cloud, the forward projection and the lagging line are not drawn.</p>}
      </Panel>
      {id && series.data && <OrderBook id={id} symbol={series.data.instrument.symbol} />}
    </>
  );
}
