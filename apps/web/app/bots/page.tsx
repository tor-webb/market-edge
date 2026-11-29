"use client";
import { useEffect, useState } from "react";
import { api, Instrument, useApi } from "@/lib/api";
import { OPERANDS } from "@/lib/indicators";
import { Spark } from "@/components/icons";
import { SimAccount } from "@/components/SimAccount";
import { Panel, State, Title } from "@/components/ui";

type Operand = { indicator: string; period: string; value: string };
type Rule = { left: Operand; op: string; right: Operand };
const OPS = [[">", "is above"], ["<", "is below"], ["crosses_above", "crosses above"], ["crosses_below", "crosses below"]];
const operand = (indicator: string, period = ""): Operand => ({ indicator, period, value: "" });
const label = (name: string) => OPERANDS.find((o) => o[0] === name)?.[1] ?? name;
const num = (v: number | null, suffix = "") => v == null ? "—" : `${v.toLocaleString(undefined, { maximumFractionDigits: 2 })}${suffix}`;

const side = (o: Operand) => o.indicator
  ? { indicator: o.indicator, ...(o.period ? { period: Number(o.period) } : {}) }
  : { value: Number(o.value) };
const body = (r: Rule) => ({ left: side(r.left), op: r.op, right: side(r.right) });
const words = (r: any) => {
  const one = (o: any) => o.indicator ? `${label(o.indicator)}${o.period ? ` (${o.period})` : ""}` : String(o.value);
  return `${one(r.left)} ${OPS.find((o) => o[0] === r.op)?.[1]} ${one(r.right)}`;
};

function Pick({ name, value, onChange, number }: { name: string; value: Operand; onChange: (o: Operand) => void; number?: boolean }) {
  const period = OPERANDS.find((o) => o[0] === value.indicator)?.[2];
  return (
    <>
      <label>{name}<select value={value.indicator} onChange={(e) => onChange({ ...value, indicator: e.target.value, period: "" })}>
        {number && <option value="">A number</option>}
        {OPERANDS.map(([v, text]) => <option key={v} value={v}>{text}</option>)}</select></label>
      {!value.indicator && <label>{name} number<input type="number" step="any" required value={value.value} onChange={(e) => onChange({ ...value, value: e.target.value })} /></label>}
      {period && <label>{name} length<input type="number" min="2" max="100" placeholder={String(period)} value={value.period} onChange={(e) => onChange({ ...value, period: e.target.value })} /></label>}
    </>
  );
}

function RuleRow({ title, rule, onChange }: { title: string; rule: Rule; onChange: (r: Rule) => void }) {
  return (
    <fieldset>
      <legend>{title}</legend>
      <div className="row">
        <Pick name="First" value={rule.left} onChange={(left) => onChange({ ...rule, left })} />
        <label>Condition<select value={rule.op} onChange={(e) => onChange({ ...rule, op: e.target.value })}>
          {OPS.map(([v, text]) => <option key={v} value={v}>{text}</option>)}</select></label>
        <Pick name="Second" number value={rule.right} onChange={(right) => onChange({ ...rule, right })} />
      </div>
    </fieldset>
  );
}

function Results({ r }: { r: any }) {
  const figures: [string, string][] = [
    ["Return after costs", num(r.net_return_pct, "%")], ["Just buying and holding", num(r.buy_and_hold_pct, "%")],
    ["Closed trades", String(r.trades)], ["Winning trades", num(r.win_rate_pct, "%")], ["Largest fall from a peak", num(r.max_drawdown_pct, "%")],
    ["Profit factor", num(r.profit_factor)], ["Average win", num(r.average_win)], ["Average loss", num(r.average_loss)],
    ["Sharpe ratio", num(r.sharpe)], ["Sortino ratio", num(r.sortino)], ["Time in the market", num(r.exposure_pct, "%")],
  ];
  return (
    <Panel title="Backtest result (simulated prices)">
      <dl className="figures">{figures.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
      <div className="equity"><Spark values={r.equity.map((p: any) => p.equity)} up={r.net_return_pct >= 0} width={600} height={140} /></div>
      {r.skipped_for_cash > 0 && <p className="error">{r.skipped_for_cash} entries were skipped because the capital could not cover them.</p>}
      {r.stopped_by_loss_limit && <p className="error">The daily loss limit stopped this strategy.</p>}
      {r.still_holding && <p className="muted">A position was still open at the end; it is valued at the last price.</p>}
      <p className="muted">Starting capital 100,000, commission 0.1% and slippage 0.05% each way. Orders fill at the next candle's open. If one candle reaches both the stop and the target, the stop counts. Ratios are annualised assuming a market that never closes. Prices are invented, so this says nothing about how the rules would do in a real market.</p>
    </Panel>
  );
}

function Builder({ account }: { account: string }) {
  const instruments = useApi<Instrument[]>("/instruments");
  const bots = useApi<any[]>(`/bots/${account}`);
  const [name, setName] = useState("My bot");
  const [instrument, setInstrument] = useState("");
  const [interval, setIntervalName] = useState("1h");
  const [entry, setEntry] = useState<Rule>({ left: operand("price"), op: "crosses_above", right: operand("sma", "20") });
  const [exit, setExit] = useState<Rule>({ left: operand("price"), op: "crosses_below", right: operand("sma", "20") });
  const [limits, setLimits] = useState({ quantity: "1", stop_loss_pct: "5", take_profit_pct: "10", max_daily_trades: "5", max_daily_loss: "" });
  const [result, setResult] = useState<any>(null);
  const [message, setMessage] = useState({ text: "", bad: false });
  const [busy, setBusy] = useState(false);

  useEffect(() => { if (!instrument && instruments.data?.[0]) setInstrument(instruments.data[0].id); }, [instruments.data, instrument]);
  useEffect(() => {
    const timer = setInterval(bots.reload, 15000);
    return () => clearInterval(timer);
  }, [bots.reload]);
  // A result belongs to the settings it was run with
  useEffect(() => setResult(null), [instrument, interval, entry, exit, limits]);

  const strategy = () => ({
    interval, entry: body(entry), exit: body(exit),
    ...Object.fromEntries(Object.entries(limits).filter(([, v]) => v !== "").map(([k, v]) => [k, Number(v)])),
  });
  async function act(action: () => Promise<string>) {
    setBusy(true);
    try { setMessage({ text: await action(), bad: false }); }
    catch (e) { setMessage({ text: (e as Error).message, bad: true }); }
    await bots.reload();
    setBusy(false);
  }
  const limit = (key: keyof typeof limits, text: string, props: object) => (
    <label>{text}<input type="number" step="any" value={limits[key]} onChange={(e) => setLimits({ ...limits, [key]: e.target.value })} {...props} /></label>
  );

  return (
    <>
      {message.text && <p className={message.bad ? "error" : "up"} role="status">{message.text}</p>}
      <Panel title="Build a bot">
        <form onSubmit={(e) => {
          e.preventDefault();
          const save = (e.nativeEvent as SubmitEvent).submitter?.getAttribute("value") === "save";
          act(async () => {
            if (save) {
              await api(`/bots/${account}`, "POST", { name, instrument_id: instrument, strategy: strategy() });
              return "Bot saved. It does nothing until you start it.";
            }
            setResult(await api("/backtest", "POST", { instrument_id: instrument, strategy: strategy() }));
            return "Backtest finished.";
          });
        }}>
          <div className="row">
            <label>Bot name<input value={name} onChange={(e) => setName(e.target.value)} required maxLength={60} /></label>
            <label>Instrument<select value={instrument} onChange={(e) => setInstrument(e.target.value)}>
              {instruments.data?.map((i) => <option key={i.id} value={i.id}>{i.symbol} · {i.name} ({i.currency})</option>)}</select></label>
            <label>Candle<select value={interval} onChange={(e) => setIntervalName(e.target.value)}>
              {["5m", "15m", "30m", "1h", "4h", "1d"].map((v) => <option key={v}>{v}</option>)}</select></label>
          </div>
          <RuleRow title="Buy when" rule={entry} onChange={setEntry} />
          <RuleRow title="Sell when" rule={exit} onChange={setExit} />
          <fieldset>
            <legend>Size and risk limits</legend>
            <div className="row">
              {limit("quantity", "Quantity per buy", { required: true, min: 0 })}
              {limit("stop_loss_pct", "Stop loss %", { min: 0 })}
              {limit("take_profit_pct", "Take profit %", { min: 0 })}
              {limit("max_daily_trades", "Most buys per day", { min: 1, max: 100, step: 1, required: true })}
              {limit("max_daily_loss", "Stop after daily loss of", { min: 0 })}
            </div>
          </fieldset>
          <div className="row">
            <button value="test" disabled={busy || !instrument}>Run backtest</button>
            <button value="save" className="ghost" disabled={busy || !instrument}>Save bot</button>
          </div>
        </form>
      </Panel>
      {result && <Results r={result} />}
      <Panel title="Your bots on this account">
        <div className="row">
          <button className="ghost" disabled={busy} onClick={() => act(async () => {
            const r = await api("/bots/stop-all", "POST");
            return `Stopped ${r.stopped} running bot(s) across all your accounts.`;
          })}>Stop all my bots</button>
        </div>
        <p className="muted">Running bots are checked by a background worker about every 30 seconds. If the worker is not running they do nothing, including stop losses. Check “last checked” below. Stopping a bot does not sell what it holds.</p>
        <State error={bots.error} loading={!bots.data} empty={bots.data?.length === 0 && "No bots yet."}>
          {bots.data?.map((b) => (
            <fieldset key={b.id}>
              <legend>{b.name} · {b.symbol} · {b.strategy.interval} · {b.running ? "RUNNING" : "stopped"}</legend>
              <p>Buy {b.strategy.quantity} when {words(b.strategy.entry)}. Sell when {words(b.strategy.exit)}.
                {b.strategy.stop_loss_pct && ` Stop loss ${b.strategy.stop_loss_pct}%.`}{b.strategy.take_profit_pct && ` Take profit ${b.strategy.take_profit_pct}%.`}</p>
              <p className="muted">Holding {b.holding}{b.entry_price ? ` bought at ${b.entry_price}` : ""}. Last checked: {b.checked_at ? new Date(b.checked_at).toLocaleString() : "never"}.</p>
              <div className="row">
                <button disabled={busy} onClick={() => act(async () => {
                  await api(`/bots/${b.id}/${b.running ? "stop" : "start"}`, "POST");
                  return b.running ? "Bot stopped." : "Bot started. It acts on candles that finish from now on.";
                })}>{b.running ? "Stop" : "Start"}</button>
                {!b.running && <button className="ghost" disabled={busy} onClick={() => act(async () => {
                  await api(`/bots/${b.id}`, "DELETE");
                  return "Bot deleted.";
                })}>Delete</button>}
              </div>
              {b.log.length > 0 && <ul className="log">{b.log.map((l: any, i: number) => <li key={i}>{new Date(l.at).toLocaleString()}: {l.message}</li>)}</ul>}
            </fieldset>
          ))}
        </State>
      </Panel>
    </>
  );
}

export default function Bots() {
  return (
    <>
      <Title sub="Set rules, test them, then let them trade virtual money">Trading bots</Title>
      <div className="banner">SIMULATED. Bots trade virtual money at invented prices only. They cannot connect to a broker or use real money.</div>
      <SimAccount>{(id) => <Builder account={id} />}</SimAccount>
    </>
  );
}
