"use client";
import Link from "next/link";
import { api, Instrument } from "@/lib/api";

export default function InstrumentTable({ items, watched, onChange }:
  { items: Instrument[]; watched: Set<string>; onChange: () => void }) {
  return (
    <div className="scroll">
      <table>
        <thead><tr><th>Symbol</th><th>Name</th><th>Class</th><th>Exchange</th><th>Currency</th><th></th></tr></thead>
        <tbody>
          {items.map((i) => (
            <tr key={i.id}>
              <td><b>{i.symbol}</b></td>
              <td>{i.name}{i.custom && <span className="tag">added by you</span>}</td>
              <td>{i.asset_class}</td><td>{i.exchange_code ?? "—"}</td><td>{i.currency}</td>
              <td className="actions">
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
