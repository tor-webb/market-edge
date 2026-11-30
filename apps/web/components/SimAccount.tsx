"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { useApi } from "@/lib/api";
import { Panel, State } from "./ui";

/** Futures and bots only work on paper accounts with simulated prices. */
export function SimAccount({ children, any, label = "Paper account" }:
  { children: (accountId: string) => React.ReactNode; any?: boolean; label?: string }) {
  const accounts = useApi<{ id: string; name: string; price_source: string }[]>("/paper/accounts");
  const list = accounts.data?.filter((a) => any || a.price_source === "simulated") ?? [];
  const [id, setId] = useState("");
  useEffect(() => { if (!id && list[0]) setId(list[0].id); }, [list, id]);
  return (
    <State error={accounts.error} loading={!accounts.data}>
      {list.length ? <>
        <div className="row"><label>{label}<select value={id} onChange={(e) => setId(e.target.value)}>
          {list.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</select></label></div>
        {id && <div key={id}>{children(id)}</div>}
      </> : (
        <Panel title="No simulated account yet">
          <p>Create a paper account with simulated prices and add virtual funds first.</p>
          <Link href="/paper" className="primary button">Go to Paper Trading</Link>
        </Panel>
      )}
    </State>
  );
}
