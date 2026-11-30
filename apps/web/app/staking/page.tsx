"use client";
import { useEffect, useState } from "react";
import { api, useApi } from "@/lib/api";
import { money, useAction } from "@/lib/useAction";
import { SimAccount } from "@/components/SimAccount";
import { Panel, State, Title } from "@/components/ui";

function Stakes({ account }: { account: string }) {
  const state = useApi<any>(`/wallet/${account}`);
  const { message, busy, run, forget } = useAction(state.reload);
  const [asset, setAsset] = useState("");

  useEffect(() => {
    const timer = setInterval(state.reload, 15000);
    return () => clearInterval(timer);
  }, [state.reload]);

  const options = state.data?.assets.filter((a: any) => Number(a.staking_rate) > 0 && Number(a.free) > 0) ?? [];
  const chosen = options.find((a: any) => a.asset === asset) ?? options[0];

  return (
    <State error={state.error} loading={!state.data}>
      {message.text && <p className={message.bad ? "error" : "up"} role="status">{message.text}</p>}
      <Panel title="Stake">
        <State empty={!chosen && "Nothing in this wallet can be staked right now."}>
          {chosen && <form onChange={forget} onSubmit={async (e) => {
            e.preventDefault();
            const form = e.currentTarget;
            const amount = String(new FormData(form).get("amount"));
            if (await run(async (key) => {
              await api(`/wallet/${account}/stakes`, "POST", { asset: chosen.asset, amount, idempotency_key: key });
              return `Staked ${amount} ${chosen.asset} (demo).`;
            })) form.reset();
          }}>
            <div className="row">
              <label>Asset<select value={chosen.asset} onChange={(e) => setAsset(e.target.value)}>
                {options.map((a: any) => <option key={a.asset}>{a.asset}</option>)}</select></label>
              <label>Amount to stake<input name="amount" type="number" step="any" min="0" required /></label>
              <button disabled={busy}>Stake</button>
            </div>
            <p className="muted">Free: {money(chosen.free)} {chosen.asset}. Practice reward: {money(Number(chosen.staking_rate) * 100)}% a year.</p>
          </form>}
        </State>
        <p className="muted">Rewards are made up for practice and credited as new demo units when you unstake. You can unstake at any time. Real staking can lock funds, lose value and carries no guaranteed return.</p>
      </Panel>
      <Panel title="Your stakes">
        <State empty={!state.data?.stakes.length && "No stakes yet."}>
          <div className="scroll"><table>
            <thead><tr><th>Since</th><th>Staked</th><th className="num">Rate</th><th className="num">Reward</th><th>Status</th><th></th></tr></thead>
            <tbody>{state.data?.stakes.map((s: any) => <tr key={s.id}><td>{new Date(s.since).toLocaleString()}</td>
              <td>{money(s.amount)} {s.asset}</td><td className="num">{money(Number(s.rate) * 100)}%</td><td className="num">{money(s.reward)}</td>
              <td>{s.status === "open" ? "Staking" : "Returned"}</td>
              <td>{s.status === "open" && <button className="ghost" disabled={busy} onClick={() => run(async () => {
                const r = await api(`/wallet/${account}/stakes/${s.id}/unstake`, "POST");
                return `Unstaked with a reward of ${money(r.reward)} ${s.asset}.`;
              })}>Unstake</button>}</td></tr>)}</tbody>
          </table></div>
        </State>
      </Panel>
    </State>
  );
}

export default function Staking() {
  return (
    <>
      <Title sub="Lock demo money or tokens and watch a practice reward build">Staking</Title>
      <div className="banner">DEMO ONLY. No blockchain, validator or lender is involved. The reward rate is invented and earns nothing real.</div>
      <SimAccount any label="Wallet">{(id) => <Stakes account={id} />}</SimAccount>
    </>
  );
}
