"use client";
import Link from "next/link";
import { Exchange, Instrument, useApi } from "@/lib/api";
import { Panel, State, Title } from "@/components/ui";

export default function Dashboard() {
  const watch = useApi<Instrument[]>("/watchlist");
  const exchanges = useApi<Exchange[]>("/exchanges");
  const accounts = useApi<{ id: string; name: string }[]>("/paper/accounts");
  return (
    <>
      <Title sub="Your markets at a glance">Market Dashboard</Title>
      <div className="banner">Real market data is not configured. Charts and simulated paper accounts use invented prices.</div>
      <div className="grid">
        <Panel title="Watchlist">
          <State error={watch.error} loading={!watch.data} empty={watch.data?.length === 0 && "Nothing watched yet."}>
            <table><tbody>{watch.data?.map((i) => <tr key={i.id}><td><b>{i.symbol}</b></td><td>{i.name}</td><td>{i.currency}</td></tr>)}</tbody></table>
          </State>
          <p><Link href="/instruments">Find instruments</Link></p>
        </Panel>
        <Panel title="Paper accounts">
          <State error={accounts.error} loading={!accounts.data} empty={accounts.data?.length === 0 && "No paper account yet."}>
            <ul>{accounts.data?.map((a) => <li key={a.id}>{a.name}</li>)}</ul>
          </State>
          <p><Link href="/paper">Go to paper trading</Link></p>
        </Panel>
        <Panel title="Exchange directory">
          <State error={exchanges.error} loading={!exchanges.data}>
            <p>{exchanges.data?.filter((e) => e.region !== "International").length} African and {exchanges.data?.filter((e) => e.region === "International").length} international exchanges listed. None has a data or broker connection yet.</p>
          </State>
          <p><Link href="/markets">Browse exchanges</Link></p>
        </Panel>
      </div>
    </>
  );
}
