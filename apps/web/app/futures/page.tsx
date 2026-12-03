"use client";
import { useEffect, useRef, useState } from "react";
import { api, useApi } from "@/lib/api";
import { SimAccount } from "@/components/SimAccount";
import { Panel, State, Title } from "@/components/ui";
import { OrderBook } from "@/components/OrderBook";

type Contracts = {
  initial_margin: string; maintenance_margin: string; expiries: string[];
  contracts: { code: string; instrument_id: string; name: string; units: number; price: string }[];
};
const money = (v: string | number) => Number(v).toLocaleString(undefined, { maximumFractionDigits: 2 });
const day = (s: string) => new Date(s).toLocaleDateString(undefined, { timeZone: "UTC", dateStyle: "medium" });

function Desk({ account }: { account: string }) {
  const market = useApi<Contracts>("/futures/contracts");
  const state = useApi<any>(`/futures/${account}`);
  const [code, setCode] = useState("GOLD");
  const [count, setCount] = useState("1");
  const [message, setMessage] = useState({ text: "", bad: false });
  const [busy, setBusy] = useState(false);
  const key = useRef("");

  useEffect(() => {
    const timer = setInterval(() => { market.reload(); state.reload(); }, 15000);
    return () => clearInterval(timer);
  }, [market.reload, state.reload]);

  async function act(action: () => Promise<string>) {
    setBusy(true);
    try { setMessage({ text: await action(), bad: false }); }
    catch (e) { setMessage({ text: (e as Error).message, bad: true }); }
    await state.reload();
    setBusy(false);
  }

  const contract = market.data?.contracts.find((c) => c.code === code);
  const value = contract ? Number(contract.price) * contract.units * Number(count || 0) : 0;

  return (
    <>
      {message.text && <p className={message.bad ? "error" : "up"} role="status">{message.text}</p>}
      <div className="grid">
        <Panel title="Open a position">
          <State error={market.error} loading={!market.data}>
            <form onSubmit={(e) => {
              e.preventDefault();
              const f = new FormData(e.currentTarget);
              const side = (e.nativeEvent as SubmitEvent).submitter?.getAttribute("value") as string;
              key.current ||= crypto.randomUUID?.() ?? `${Date.now()}-${Math.random()}`;
              act(async () => {
                await api(`/futures/${account}`, "POST", {
                  contract: code, side, contracts: Number(count), expiry_index: Number(f.get("expiry")), idempotency_key: key.current,
                });
                key.current = "";
                return `Opened ${side} ${count} ${code} (simulated).`;
              });
            }} onChange={() => { key.current = ""; }}>
              <div className="row">
                <label>Contract<select value={code} onChange={(e) => setCode(e.target.value)}>
                  {market.data?.contracts.map((c) => <option key={c.code} value={c.code}>{c.name}</option>)}</select></label>
                <label>Contracts<input value={count} onChange={(e) => setCount(e.target.value)} type="number" min="1" max="1000" step="1" required /></label>
                <label>Expires<select name="expiry">
                  {market.data?.expiries.map((x, i) => <option key={x} value={i}>{day(x)}</option>)}</select></label>
              </div>
              {contract && <p className="muted">One contract is {contract.units} units at {money(contract.price)} USD (simulated).
                This position is worth {money(value)} USD and holds {money(value * Number(market.data!.initial_margin))} USD as margin.</p>}
              <div className="row">
                <button name="side" value="long" disabled={busy}>Buy (long)</button>
                <button name="side" value="short" className="ghost" disabled={busy}>Sell (short)</button>
              </div>
            </form>
          </State>
        </Panel>
        <Panel title="How these work">
          <p>A long position gains when the price rises. A short position gains when it falls.</p>
          <p>You put up 10% of the value as margin, so a 1% price move changes your margin by about 10%. If the margin left falls to 5% of the position value, the position is closed for you. In a fast move you can lose more than the margin.</p>
          <p className="muted">Checks run when you open this page and, if the background worker is running, about every 30 seconds. Contract terms are made up for practice and are not those of any exchange. If trading is suspended you cannot open or close, but expiry and forced closes still happen.</p>
        </Panel>
      </div>
      {contract && <OrderBook id={contract.instrument_id} symbol={`${code} future`} />}
      <Panel title="Futures positions">
        <State error={state.error} loading={!state.data}>
          {state.data && <>
            <p>Virtual cash: <b>{money(state.data.cash)} USD</b>. Free to use: <b>{money(state.data.available)} USD</b>.
              {Number(state.data.cash) === 0 && " Add USD on the Paper Trading page to start."}</p>
            <State empty={!state.data.positions.length && "No futures positions."}>
              <div className="scroll"><table>
                <thead><tr><th>Contract</th><th>Position</th><th>Entry</th><th>Price now / exit</th><th>Margin</th><th>Gain / loss</th><th>Expires</th><th>Status</th><th></th></tr></thead>
                <tbody>{state.data.positions.map((p: any) => (
                  <tr key={p.id}><td>{p.contract}</td><td>{p.contracts > 0 ? "Long" : "Short"} {Math.abs(p.contracts)}</td>
                    <td>{money(p.entry_price)}</td><td>{money(p.price)}</td><td>{money(p.margin)}</td>
                    <td className={Number(p.pnl) < 0 ? "down" : "up"}>{money(p.pnl)}</td><td>{day(p.expiry)}</td><td>{p.status}</td>
                    <td>{p.status === "open" && <button className="ghost" disabled={busy} onClick={() => act(async () => {
                      const r = await api(`/futures/${account}/${p.id}/close`, "POST");
                      return `Closed with ${money(r.pnl)} USD gain or loss before fees.`;
                    })}>Close</button>}</td></tr>
                ))}</tbody>
              </table></div>
            </State>
          </>}
        </State>
      </Panel>
    </>
  );
}

export default function Futures() {
  return (
    <>
      <Title sub="Practise long and short with margin">Futures</Title>
      <div className="banner">SIMULATED. Virtual money and invented prices. No exchange or broker is connected. Leverage multiplies losses as well as gains.</div>
      <SimAccount>{(id) => <Desk account={id} />}</SimAccount>
    </>
  );
}
