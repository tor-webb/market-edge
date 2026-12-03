"use client";
import Link from "next/link";
import { Spark } from "@/components/icons";
import { Exchange, Instrument, useApi } from "@/lib/api";
import { Panel, State, Title } from "@/components/ui";

type Quote = Instrument & { price: string; change: number; spark: number[] };
const pct = (v: number) => `${v < 0 ? "▼" : "▲"} ${Math.abs(v).toFixed(2)}%`;
const tone = (v: number) => (v < 0 ? "down" : "up");

export default function Dashboard() {
  const market = useApi<{ items: Quote[] }>("/simulated");
  const watch = useApi<Instrument[]>("/watchlist");
  const exchanges = useApi<Exchange[]>("/exchanges");
  const accounts = useApi<{ id: string; name: string }[]>("/paper/accounts");
  const items = market.data?.items ?? [];
  const movers = [...items].sort((a, b) => Math.abs(b.change) - Math.abs(a.change)).slice(0, 6);
  const heads = items.filter((i) => ["SCOM", "DANGCEM", "BTC/USD", "XAU"].includes(i.symbol));

  return (
    <>
      <Title sub="Your practice markets at a glance">Market Dashboard</Title>
      <div className="banner">Real market data is not configured. Every price on this page is simulated: invented for practice.</div>
      <State error={market.error} loading={!market.data}>
        <div className="stats">
          {heads.map((i) => (
            <Link key={i.id} href={`/charts?instrument=${i.id}`} className="stat">
              <span>{i.name}</span>
              <b>{Number(i.price).toFixed(2)}</b>
              <em className={tone(i.change)}>{pct(i.change)}</em>
              <Spark values={i.spark} up={i.spark[i.spark.length - 1] >= i.spark[0]} width={200} height={36} />
            </Link>
          ))}
        </div>
        <div className="grid">
          <Panel title="Biggest moves today (simulated)">
            <div className="scroll"><table>
              <thead><tr><th>Symbol</th><th className="num">Price</th><th className="num">Change</th><th>24 hours</th></tr></thead>
              <tbody>{movers.map((i) => (
                <tr key={i.id}><td><Link href={`/charts?instrument=${i.id}`}>{i.symbol}</Link></td>
                  <td className="num">{Number(i.price).toFixed(2)}</td><td className={`num ${tone(i.change)}`}>{pct(i.change)}</td>
                  <td><Spark values={i.spark} up={i.spark[i.spark.length - 1] >= i.spark[0]} /></td></tr>
              ))}</tbody>
            </table></div>
          </Panel>
          <Panel title="Heatmap (simulated)">
            <div className="heatmap">
              {[...items].sort((x, y) => Math.abs(y.change) - Math.abs(x.change)).map((i, n) => {
                const strength = Math.min(Math.abs(i.change) / 3, 1);
                const colour = i.change < 0 ? "--down" : "--up";
                return (
                  <Link key={i.id} href={`/charts?instrument=${i.id}`} className={n < 2 ? "tile big" : n < 6 ? "tile mid" : "tile"}
                    style={{ background: `linear-gradient(145deg, color-mix(in srgb, var(${colour}) ${28 + strength * 52}%, var(--panel)), color-mix(in srgb, var(${colour}) ${10 + strength * 22}%, var(--bg)))`,
                      borderColor: `color-mix(in srgb, var(${colour}) ${35 + strength * 40}%, transparent)` }}>
                    <b>{i.symbol}</b><strong>{pct(i.change)}</strong><span>{Number(i.price).toFixed(2)}</span>
                    {n < 6 && <Spark values={i.spark} up={i.change >= 0} width={120} height={26} />}
                  </Link>
                );
              })}
            </div>
          </Panel>
        </div>
      </State>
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
