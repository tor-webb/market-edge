"use client";
import { useState } from "react";
import { api, ASSET_CLASSES, Exchange, Instrument, useApi } from "@/lib/api";
import InstrumentTable from "@/components/InstrumentTable";
import { Panel, State, Title } from "@/components/ui";

export default function Instruments() {
  const [q, setQ] = useState("");
  const [cls, setCls] = useState("");
  const [error, setError] = useState("");
  const items = useApi<Instrument[]>(`/instruments?q=${encodeURIComponent(q)}${cls ? `&asset_class=${cls}` : ""}`);
  const watch = useApi<Instrument[]>("/watchlist");
  const exchanges = useApi<Exchange[]>("/exchanges");

  async function add(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = Object.fromEntries(new FormData(form)) as Record<string, string>;
    try {
      await api("/instruments", "POST", { ...f, currency: f.currency.toUpperCase(), exchange_code: f.exchange_code || null });
      form.reset(); setError(""); items.reload();
    } catch (err) { setError((err as Error).message); }
  }

  return (
    <>
      <Title sub="Search every asset class">Instruments</Title>
      <Panel title="Search">
        <div className="row">
          <label>Symbol or name<input value={q} onChange={(e) => setQ(e.target.value)} /></label>
          <label>Asset class<select value={cls} onChange={(e) => setCls(e.target.value)}>
            <option value="">All</option>{ASSET_CLASSES.map((c) => <option key={c}>{c}</option>)}
          </select></label>
        </div>
        <State error={items.error} loading={!items.data} empty={items.data?.length === 0 && "No match. Add it below."}>
          <InstrumentTable items={items.data ?? []} watched={new Set(watch.data?.map((i) => i.id))} onChange={watch.reload} />
        </State>
      </Panel>
      <Panel title="Add your own instrument (private to you)">
        <form className="row" onSubmit={add}>
          <label>Asset class<select name="asset_class">{ASSET_CLASSES.map((c) => <option key={c}>{c}</option>)}</select></label>
          <label>Symbol<input name="symbol" required maxLength={30} /></label>
          <label>Name<input name="name" required maxLength={120} /></label>
          <label>Currency<input name="currency" required pattern="[A-Za-z]{3}" size={4} placeholder="KES" /></label>
          <label>Exchange (optional)<select name="exchange_code"><option value="">None</option>
            {exchanges.data?.map((x) => <option key={x.code} value={x.code}>{x.name}</option>)}</select></label>
          <button>Add</button>
        </form>
        <p className="muted">Bonds are quoted per 100 of face value; enter the face value as the quantity.</p>
        {error && <p className="error" role="alert">{error}</p>}
      </Panel>
    </>
  );
}
