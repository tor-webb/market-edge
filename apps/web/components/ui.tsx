"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { api, BRAND } from "@/lib/api";
import { Icon, Logo } from "./icons";

const GROUPS: [string, [string, string, string][]][] = [
  ["Markets", [["/dashboard", "Dashboard", "dashboard"], ["/markets", "Global Markets", "markets"],
    ["/instruments", "Instruments", "search"], ["/watchlist", "Watchlist", "star"], ["/charts", "Charts", "chart"]]],
  ["Practise", [["/paper", "Paper Trading", "trade"], ["/futures", "Futures", "futures"], ["/bots", "Bots", "bots"], ["/assistant", "Assistant", "assistant"], ["/academy", "Academy", "academy"]]],
  ["Demo wallet", [["/wallet", "Wallet", "wallet"], ["/launchpad", "Launch tokens", "launch"], ["/staking", "Staking", "stake"]]],
  ["Intelligence", [["/research", "Research", "research"], ["/news", "News", "news"]]],
  ["You", [["/account", "Account", "account"], ["/identity", "Verify identity", "identity"]]],
];
// Pages shown without the workspace frame
const PLAIN = ["/", "/login", "/forgot", "/reset", "/verify"];

type Me = { email: string; is_admin: boolean };
type Quote = { id: string; symbol: string; price: string; change: number };

function Ticker() {
  const [items, setItems] = useState<Quote[]>([]);
  useEffect(() => {
    const load = () => api("/simulated").then((r) => setItems(r.items)).catch(() => setItems([]));
    load();
    const timer = setInterval(load, 30000);
    return () => clearInterval(timer);
  }, []);
  if (!items.length) return null;
  return (
    <div className="ticker scroll" aria-label="Simulated prices">
      <span className="chip">Simulated</span>
      {items.map((i) => (
        <Link key={i.id} href={`/charts?instrument=${i.id}`}>
          <b>{i.symbol}</b> {Number(i.price).toFixed(2)}{" "}
          <span className={i.change < 0 ? "down" : "up"}>{i.change < 0 ? "▼" : "▲"} {Math.abs(i.change).toFixed(2)}%</span>
        </Link>
      ))}
    </div>
  );
}

export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const [me, setMe] = useState<Me | null>(null);
  const [open, setOpen] = useState(false);
  const plain = PLAIN.includes(path);
  useEffect(() => {
    setOpen(false);
    api("/auth/me").then(setMe).catch(() => setMe(null));
  }, [path]);

  function toggleTheme() {
    const next = document.documentElement.dataset.theme === "light" ? "dark" : "light";
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem("theme", next); } catch {}
  }

  const groups = me?.is_admin ? [...GROUPS, ["Staff", [["/admin", "Identity review", "admin"]]] as (typeof GROUPS)[number]] : GROUPS;
  return (
    <div className={plain ? "plain" : "app"}>
      {!plain && (
        <aside className={open ? "open" : ""}>
          <Link href="/dashboard" className="brand"><Logo /> Market Edge</Link>
          <nav aria-label="Main">
            {groups.map(([group, links]) => (
              <div key={group}>
                <p>{group}</p>
                {links.map(([href, label, icon]) => (
                  <Link key={href} href={href} className={path.startsWith(href) ? "active" : ""}><Icon name={icon} />{label}</Link>
                ))}
              </div>
            ))}
          </nav>
        </aside>
      )}
      <div className="frame">
        <header>
          {plain ? <Link href="/" className="brand"><Logo /> Market Edge</Link> : (
            <button className="ghost menu" aria-label="Menu" aria-expanded={open} onClick={() => setOpen(!open)}><Icon name="menu" /></button>
          )}
          <span className="mode">{plain ? "" : (
            <span className="modes" role="group" aria-label="Mode">
              <span className="on" aria-current="true">Demo</span>
              <Link href="/real" title="Real mode is locked">Real 🔒</Link>
            </span>)}</span>
          <button className="ghost" onClick={toggleTheme} aria-label="Light or dark theme"><Icon name="theme" /></button>
          {me ? (
            <button className="ghost" title={me.email} onClick={async () => {
              await api("/auth/logout", "POST"); window.location.href = "/login";
            }}>Sign out</button>
          ) : <Link href="/login" className="ghost button">Sign in</Link>}
        </header>
        {!plain && me && <Ticker />}
        <main>{children}</main>
        <footer>{BRAND}. Paper trading only. No live market data or live trading is connected. Simulated prices are invented. Not investment advice.</footer>
      </div>
    </div>
  );
}

export function Title({ children, sub }: { children: React.ReactNode; sub: string }) {
  return <div className="title"><h1>{children}</h1><span>{sub}</span></div>;
}

export function Panel({ title, children }: { title: string; children: React.ReactNode }) {
  return <section className="panel"><h2>{title}</h2><div className="body">{children}</div></section>;
}

export function State({ error, loading, empty, children }:
  { error?: string; loading?: boolean; empty?: string | false; children?: React.ReactNode }) {
  if (error) return <p className="error" role="alert">{error}</p>;
  if (loading) return <div className="skeleton" aria-label="Loading" />;
  if (empty) return <p className="muted">{empty}</p>;
  return <>{children}</>;
}
