"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { api, Instrument, useApi } from "@/lib/api";
import { Panel, State, Title } from "@/components/ui";

const when = (s: string) => new Date(s).toLocaleString();

export default function Paper() {
  const accounts = useApi<{ id: string; name: string; price_source: string }[]>("/paper/accounts");
  const instruments = useApi<Instrument[]>("/instruments");
  const [accountId, setAccountId] = useState("");
  const [instrumentId, setInstrumentId] = useState("");
  const [orderType, setOrderType] = useState("market");
  const [message, setMessage] = useState({ text: "", bad: false });
  const [busy, setBusy] = useState(false);
  const key = useRef("");

  useEffect(() => { if (!accountId && accounts.data?.[0]) setAccountId(accounts.data[0].id); }, [accounts.data, accountId]);
  useEffect(() => {
    if (instrumentId || !instruments.data?.length) return;
    const asked = new URLSearchParams(window.location.search).get("instrument");
    setInstrumentId(instruments.data.find((i) => i.id === asked)?.id ?? instruments.data[0].id);
  }, [instruments.data, instrumentId]);

  const state = useApi<any>(accountId ? `/paper/accounts/${accountId}` : null);
  const price = useApi<any>(instrumentId ? `/paper/prices/${instrumentId}` : null);
  const instrument = instruments.data?.find((i) => i.id === instrumentId);
  const simulated = accounts.data?.find((a) => a.id === accountId)?.price_source === "simulated";
  const sim = useApi<{ price: string }>(simulated && instrumentId ? `/simulated/${instrumentId}?count=2` : null);

  // Simulated prices move on their own; refreshing also lets waiting orders fill.
  useEffect(() => {
    if (!simulated) return;
    const timer = setInterval(() => { state.reload(); sim.reload(); }, 15000);
    return () => clearInterval(timer);
  }, [simulated, state.reload, sim.reload]);

  function submit(action: (f: Record<string, string>) => Promise<string>) {
    return async (e: React.FormEvent<HTMLFormElement>) => {
      e.preventDefault();
      const form = e.currentTarget;
      const f = Object.fromEntries(new FormData(form)) as Record<string, string>;
      setBusy(true);
      try {
        const text = await action(f);
        setMessage({ text, bad: /rejected/i.test(text) });
        form.reset();
      } catch (err) { setMessage({ text: (err as Error).message, bad: true }); }
      await Promise.all([state.reload(), price.reload(), sim.reload()]);
      setBusy(false);
    };
  }

  const createAccount = submit(async (f) => {
    const a = await api("/paper/accounts", "POST", {
      name: f.name, price_source: f.price_source, commission_rate: String(Number(f.commission || 0) / 100), slippage_rate: String(Number(f.slippage || 0) / 100),
    });
    await accounts.reload(); setAccountId(a.id);
    return "Paper account created. Add virtual funds next.";
  });
  const fund = submit(async (f) => {
    await api(`/paper/accounts/${accountId}/funds`, "POST", { currency: f.currency.toUpperCase(), amount: f.amount });
    return "Virtual funds added.";
  });
  const recordPrice = submit(async (f) => {
    await api("/paper/prices", "POST", { instrument_id: instrumentId, price: f.price });
    return "Price recorded. Waiting orders were checked against it.";
  });
  const order = submit(async (f) => {
    // The key is kept until the server answers, so a retry cannot create a second order.
    key.current ||= crypto.randomUUID?.() ?? `${Date.now()}-${Math.random()}`;
    const result = await api(`/paper/accounts/${accountId}/orders`, "POST", {
      instrument_id: instrumentId, idempotency_key: key.current, side: f.side, order_type: orderType,
      quantity: f.quantity, trigger_price: orderType === "market" ? null : f.trigger_price, note: f.note,
    });
    key.current = "";
    return result.status === "filled" ? `Simulated order filled at ${result.fill_price}.`
      : result.status === "open" ? "Simulated order is waiting for its price." : `Order ${result.status}: ${result.reason}`;
  });

  const s = state.data;
  return (
    <>
      <Title sub="Practise with virtual money">Paper Trading</Title>
      <div className="banner">SIMULATED. No real money or broker. Prices are either invented by a simulator or typed in by you, so results say nothing about real markets. No leverage or short selling here; practice futures have their own page.</div>
      {message.text && <p className={message.bad ? "error" : "up"} role="status">{message.text}</p>}

      <div className="grid">
        <Panel title="Account">
          <State error={accounts.error} loading={!accounts.data}>
            {!!accounts.data?.length && (
              <label>Active account<select value={accountId} onChange={(e) => setAccountId(e.target.value)}>
                {accounts.data.map((a) => <option key={a.id} value={a.id}>{a.name} ({a.price_source === "simulated" ? "simulated prices" : "typed prices"})</option>)}</select></label>
            )}
            <form className="row" onSubmit={createAccount}>
              <label>New account name<input name="name" required maxLength={60} /></label>
              <label>Prices<select name="price_source">
                <option value="simulated">Simulated</option><option value="manual">I type them in</option></select></label>
              <label>Commission %<input name="commission" type="number" step="0.01" min="0" max="10" size={6} /></label>
              <label>Slippage %<input name="slippage" type="number" step="0.01" min="0" max="10" size={6} /></label>
              <button disabled={busy}>Create</button>
            </form>
          </State>
          {accountId && (
            <form className="row" onSubmit={fund}>
              <label>Currency<input name="currency" required pattern="[A-Za-z]{3}" size={4} defaultValue={instrument?.currency ?? "KES"} /></label>
              <label>Virtual amount<input name="amount" type="number" step="any" min="0" required /></label>
              <button disabled={busy}>Add funds</button>
            </form>
          )}
        </Panel>

        <Panel title="Order ticket">
          <label>Instrument<select value={instrumentId} onChange={(e) => { setInstrumentId(e.target.value); key.current = ""; }}>
            {instruments.data?.map((i) => <option key={i.id} value={i.id}>{i.symbol} · {i.name} ({i.currency})</option>)}</select></label>
          {simulated ? (
            <p className="muted">Simulated price (invented, not market data): <b>{sim.data?.price ?? "…"}</b> {instrument?.currency}.{" "}
              <Link href={`/charts?instrument=${instrumentId}`}>See chart</Link></p>
          ) : (<>
          <p className="muted">{price.data?.price
            ? `Your price: ${price.data.price} ${instrument?.currency}, entered ${when(price.data.at)}${price.data.usable ? "" : " (stale)"}`
            : "No price entered yet."}</p>
          <form className="row" onSubmit={recordPrice}>
            <label>Enter a price<input name="price" type="number" step="any" min="0" required /></label>
            <button className="ghost" disabled={busy || !instrumentId}>Record price</button>
          </form>
          </>)}
          <form className="row" onSubmit={order} onChange={() => { key.current = ""; }}>
            <label>Side<select name="side"><option value="buy">Buy</option><option value="sell">Sell</option></select></label>
            <label>Type<select value={orderType} onChange={(e) => setOrderType(e.target.value)}>
              <option value="market">Market</option><option value="limit">Limit</option><option value="stop">Stop</option></select></label>
            <label>Quantity<input name="quantity" type="number" step="any" min="0" required /></label>
            {orderType !== "market" && <label>{orderType === "limit" ? "Limit" : "Stop"} price<input name="trigger_price" type="number" step="any" min="0" required /></label>}
            <label>Journal note<input name="note" maxLength={500} /></label>
            <button disabled={busy || !accountId || !instrumentId}>Place simulated order</button>
          </form>
        </Panel>
      </div>

      {accountId && (
        <State error={state.error} loading={!s}>
          {s && <>
            <div className="grid">
              <Panel title="Virtual cash">
                <State empty={!s.cash.length && "No funds yet."}>
                  <div className="scroll"><table><thead><tr><th>Currency</th><th>Total</th><th>Reserved</th><th>Available</th></tr></thead>
                    <tbody>{s.cash.map((c: any) => <tr key={c.currency}><td>{c.currency}</td><td>{c.total}</td><td>{c.reserved}</td><td>{c.available}</td></tr>)}</tbody></table></div>
                </State>
                {Object.entries(s.realised).map(([c, v]) => <p key={c}>Realised profit or loss: <b className={Number(v) < 0 ? "down" : "up"}>{String(v)} {c}</b></p>)}
                {Object.entries(s.fees).map(([c, v]) => <p key={c} className="muted">Fees paid: {String(v)} {c}</p>)}
              </Panel>
              <Panel title="Positions">
                <State empty={!s.positions.length && "No positions."}>
                  <div className="scroll"><table><thead><tr><th>Symbol</th><th>Quantity</th><th>Cost</th><th>Value</th><th>Gain / loss</th></tr></thead>
                    <tbody>{s.positions.map((p: any) => (
                      <tr key={p.instrument.id}><td>{p.instrument.symbol}</td><td>{p.quantity}</td><td>{p.cost} {p.instrument.currency}</td>
                        <td title={p.priced_at ? `${simulated ? "Simulated" : "Your"} price from ${when(p.priced_at)}` : ""}>{p.value ?? "—"}</td>
                        <td className={Number(p.unrealised) < 0 ? "down" : "up"}>{p.unrealised ?? "—"}</td></tr>
                    ))}</tbody></table></div>
                </State>
              </Panel>
            </div>
            <Panel title="Simulated orders">
              <State empty={!s.orders.length && "No orders."}>
                <div className="scroll"><table><thead><tr><th>Time</th><th>Order</th><th>Price</th><th>Fill</th><th>Status</th><th>Note</th><th></th></tr></thead>
                  <tbody>{s.orders.map((o: any) => (
                    <tr key={o.id}><td>{when(o.at)}</td><td>{o.side} {o.quantity} {o.symbol} ({o.order_type})</td>
                      <td>{o.trigger_price ?? "—"}</td><td>{o.fill_price ?? "—"}</td><td title={o.reason}>{o.status}{o.reason && `: ${o.reason}`}</td><td>{o.note}</td>
                      <td>{o.status === "open" && <button className="ghost" onClick={async () => {
                        try { await api(`/paper/accounts/${accountId}/orders/${o.id}/cancel`, "POST"); setMessage({ text: "Order cancelled.", bad: false }); }
                        catch (err) { setMessage({ text: (err as Error).message, bad: true }); }
                        state.reload();
                      }}>Cancel</button>}</td></tr>
                  ))}</tbody></table></div>
              </State>
            </Panel>
            <Panel title="Statement (latest 50)">
              <State empty={!s.history.length && "No transactions."}>
                <div className="scroll"><table><tbody>{s.history.map((h: any, n: number) => <tr key={n}><td>{when(h.at)}</td><td>{h.memo}</td></tr>)}</tbody></table></div>
              </State>
            </Panel>
          </>}
        </State>
      )}
    </>
  );
}
