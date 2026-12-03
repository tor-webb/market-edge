"use client";
import { useEffect } from "react";
import { useApi } from "@/lib/api";
import { Panel, State } from "./ui";

type Row = { price: string; size: string; total: string };
type Book = { mid: string; spread: string; bids: Row[]; asks: Row[]; trades: { at: string; price: string; size: string; side: string }[] };

function Side({ rows, kind, max }: { rows: Row[]; kind: "bid" | "ask"; max: number }) {
  return (
    <div className={`book-side ${kind}`}>
      <div className="book-head"><span>Price</span><span>Size</span><span>Total</span></div>
      {rows.map((r) => (
        <div key={r.price} className="book-row">
          <i style={{ width: `${(Number(r.total) / max) * 100}%` }} />
          <span className={kind === "bid" ? "up" : "down"}>{r.price}</span><span>{r.size}</span><span>{r.total}</span>
        </div>
      ))}
    </div>
  );
}

export function OrderBook({ id, symbol }: { id: string; symbol: string }) {
  const book = useApi<Book>(`/simulated/${id}/book`);
  useEffect(() => {
    const timer = setInterval(book.reload, 3000);
    return () => clearInterval(timer);
  }, [book.reload]);
  const b = book.data;
  const max = b ? Math.max(Number(b.bids.at(-1)!.total), Number(b.asks.at(-1)!.total)) : 1;
  return (
    <Panel title={`Order book and trades · ${symbol} · SIMULATED`}>
      <p className="muted">Invented for practice. These are not real buyers or sellers, and your orders do not appear in it.</p>
      <State error={book.error} loading={!b}>
        {b && <div className="book">
          <div>
            <div className="book-cols">
              <Side rows={b.bids} kind="bid" max={max} />
              <Side rows={[...b.asks].reverse().reverse()} kind="ask" max={max} />
            </div>
            <div className="book-mid"><b>{b.mid}</b><span className="muted">Spread {b.spread}</span></div>
          </div>
          <div className="book-side">
            <div className="book-head"><span>Price</span><span>Size</span><span>Time</span></div>
            {b.trades.map((t) => (
              <div key={t.at} className="book-row plain">
                <span className={t.side === "buy" ? "up" : "down"}>{t.price}</span><span>{t.size}</span>
                <span>{new Date(t.at).toLocaleTimeString()}</span>
              </div>
            ))}
          </div>
        </div>}
      </State>
    </Panel>
  );
}
