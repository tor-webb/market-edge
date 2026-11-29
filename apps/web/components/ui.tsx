"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { api, BRAND } from "@/lib/api";

const NAV = [
  ["/dashboard", "Dashboard"], ["/markets", "Global Markets"], ["/instruments", "Instruments"],
  ["/watchlist", "Watchlist"], ["/charts", "Charts"], ["/paper", "Paper Trading"], ["/research", "Research"],
  ["/news", "News"], ["/academy", "Academy"], ["/assistant", "Assistant"], ["/account", "Account"],
];

export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const [email, setEmail] = useState<string | null>(null);
  useEffect(() => { api("/auth/me").then((u) => setEmail(u.email)).catch(() => setEmail(null)); }, [path]);

  function toggleTheme() {
    const next = document.documentElement.dataset.theme === "light" ? "dark" : "light";
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem("theme", next); } catch {}
  }

  return (
    <>
      <header>
        <Link href="/" className="brand">MARKET <b>EDGE</b></Link>
        <nav aria-label="Main">
          {NAV.map(([href, label]) => (
            <Link key={href} href={href} className={path.startsWith(href) ? "active" : ""}>{label}</Link>
          ))}
        </nav>
        <div className="row">
          <button className="ghost" onClick={toggleTheme}>Light / dark</button>
          {email ? (
            <button className="ghost" title={email} onClick={async () => {
              await api("/auth/logout", "POST"); window.location.href = "/login";
            }}>Sign out</button>
          ) : <Link href="/login" className="ghost button">Sign in</Link>}
        </div>
      </header>
      <main>{children}</main>
      <footer>{BRAND} · Paper trading only. No live market data or live trading is connected. Simulated prices are invented. Not investment advice.</footer>
    </>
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
