"use client";
import Link from "next/link";
import { api, Instrument } from "@/lib/api";

export default function InstrumentTable({ items, watched, onChange }:
  { items: Instrument[]; watched: Set<string>; onChange: () => void }) {
  return (
    <div className="scroll">
      <table>
        <thead><tr><th>Symbol</th><th className="hide-sm">Name</th><th className="hide-sm">Class</th><th className="hide-sm">Exchange</th><th className="hide-sm">Currency</th><th></th></tr></thead>
        <tbody>
          {items.map((i) => (
            <tr key={i.id}>
              <td><b>{i.symbol}</b><span className="show-sm muted">{i.name}</span></td>
              <td className="hide-sm">{i.name}{i.custom && <span className="tag">added by you</span>}</td>
              <td className="hide-sm">{i.asset_class}</td><td className="hide-sm">{i.exchange_code ?? "—"}</td><td className="hide-sm">{i.currency}</td>
              <td className="actions" style={{ whiteSpace: "normal" }}>
                <button className="ghost" onClick={async () => {
                  await api(`/watchlist/${i.id}`, watched.has(i.id) ? "DELETE" : "PUT"); onChange();
                }}>{watched.has(i.id) ? "Unwatch" : "Watch"}</button>
                <Link className="ghost button" href={`/charts?instrument=${i.id}`}>Chart</Link>
                <Link className="ghost button" href={`/paper?instrument=${i.id}`}>Trade</Link>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
