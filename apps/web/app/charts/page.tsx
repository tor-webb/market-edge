"use client";
import { CandlestickSeries, ColorType, createChart, HistogramSeries, LineSeries } from "lightweight-charts";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Instrument, useApi } from "@/lib/api";
import { Panel, State, Title } from "@/components/ui";

type Candle = { time: string; open: number; high: number; low: number; close: number; volume: number };
type Series = { instrument: Instrument; price: string; candles: Candle[] };
const PERIOD = 20;

function Chart({ candles }: { candles: Candle[] }) {
  const box = useRef<HTMLDivElement>(null);
  const [theme, setTheme] = useState("dark");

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
    const [up, down, line, gold] = ["--up", "--down", "--line", "--gold"].map((n) => long(color(n)));
    const chart = createChart(box.current, {
      autoSize: true,
      layout: { background: { type: ColorType.Solid, color: "transparent" }, textColor: color("--muted") },
      grid: { vertLines: { color: line }, horzLines: { color: line } },
    });
    chart.addSeries(CandlestickSeries, { upColor: up, downColor: down, wickUpColor: up, wickDownColor: down, borderVisible: false })
      .setData(candles);
    const volume = chart.addSeries(HistogramSeries, { priceScaleId: "volume", priceFormat: { type: "volume" }, lastValueVisible: false, priceLineVisible: false });
    volume.setData(candles.map((c) => ({ time: c.time, value: c.volume, color: (c.close >= c.open ? up : down) + "66" })));
    chart.priceScale("volume").applyOptions({ scaleMargins: { top: 0.8, bottom: 0 } });
    // A moving average only where there are enough days behind it
    chart.addSeries(LineSeries, { color: gold, lineWidth: 2, priceLineVisible: false, lastValueVisible: false })
      .setData(candles.slice(PERIOD - 1).map((c, i) => ({
        time: c.time, value: candles.slice(i, i + PERIOD).reduce((sum, x) => sum + x.close, 0) / PERIOD,
      })));
    chart.timeScale().fitContent();
    return () => chart.remove();
  }, [candles, theme]);

  return <div ref={box} className="chart" data-testid="chart" />;
}

export default function Charts() {
  const instruments = useApi<Instrument[]>("/instruments");
  const [id, setId] = useState("");
  const [days, setDays] = useState(90);
  const series = useApi<Series>(id ? `/simulated/${id}?days=${days}` : null);

  useEffect(() => {
    if (id || !instruments.data?.length) return;
    const asked = new URLSearchParams(window.location.search).get("instrument");
    setId(instruments.data.find((i) => i.id === asked)?.id ?? instruments.data[0].id);
  }, [instruments.data, id]);

  return (
    <>
      <Title sub="Daily candles, volume and 20-day average">Charts</Title>
      <div className="banner">SIMULATED DATA. These prices are invented for practice. They are not the real prices of any instrument.</div>
      <Panel title={series.data ? `${series.data.instrument.symbol} · SIMULATED · ${series.data.price}` : "Chart"}>
        <div className="row">
          <label>Instrument<select value={id} onChange={(e) => setId(e.target.value)}>
            {instruments.data?.map((i) => <option key={i.id} value={i.id}>{i.symbol} · {i.name}</option>)}</select></label>
          <label>Range<select value={days} onChange={(e) => setDays(Number(e.target.value))}>
            <option value={30}>30 days</option><option value={90}>90 days</option><option value={180}>180 days</option><option value={365}>1 year</option></select></label>
          {id && <Link className="ghost button" href={`/paper?instrument=${id}`}>Trade</Link>}
        </div>
        <State error={instruments.error || series.error} loading={!series.data}>
          {series.data && <Chart candles={series.data.candles} />}
        </State>
      </Panel>
    </>
  );
}
