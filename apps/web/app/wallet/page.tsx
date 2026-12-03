"use client";
import { api, useApi } from "@/lib/api";
import { money, useAction } from "@/lib/useAction";
import { SimAccount } from "@/components/SimAccount";
import { Panel, State, Title } from "@/components/ui";

function Wallet({ account }: { account: string }) {
  const state = useApi<any>(`/wallet/${account}`);
  const { message, busy, run, forget } = useAction(state.reload);
  const s = state.data;

  return (
    <State error={state.error} loading={!s}>
      {s && <>
        {message.text && <p className={message.bad ? "error" : "up"} role="status">{message.text}</p>}
        <div className="grid">
          <Panel title="Balances">
            <State empty={!s.assets.length && "This wallet is empty."}>
              <div className="scroll"><table>
                <thead><tr><th>Asset</th><th className="num">Balance</th><th className="num">Free to send</th><th className="num">Staked</th></tr></thead>
                <tbody>{s.assets.map((a: any) => <tr key={a.asset}><td><b>{a.asset}</b></td><td className="num">{money(a.balance)}</td>
                  <td className="num">{money(a.free)}</td><td className="num">{money(a.staked)}</td></tr>)}</tbody>
              </table></div>
            </State>
            <p className="muted">This wallet's address, for receiving:</p>
            <code className="address" data-testid="address">{s.address}</code>
          </Panel>
          <Panel title="Send">
            <form onChange={forget} onSubmit={async (e) => {
              e.preventDefault();
              const form = e.currentTarget;
              const f = Object.fromEntries(new FormData(form)) as Record<string, string>;
              if (!window.confirm(`Send ${f.amount} ${f.asset} to ${f.to_address.trim()}? This cannot be undone.`)) return;
              if (await run(async (key) => {
                await api(`/wallet/${account}/transfer`, "POST", { ...f, idempotency_key: key });
                return `Sent ${f.amount} ${f.asset} (demo).`;
              })) form.reset();
            }}>
              <label>To wallet address<input name="to_address" required maxLength={60} placeholder="ME-DEMO-…" /></label>
              <div className="row">
                <label>Asset<select name="asset">{s.assets.map((a: any) => <option key={a.asset}>{a.asset}</option>)}</select></label>
                <label>Amount<input name="amount" type="number" step="any" min="0" required /></label>
                <label>Note<input name="note" maxLength={100} /></label>
              </div>
              <div className="row"><button disabled={busy || !s.assets.length}>Send</button></div>
            </form>
            <p className="muted">Sends to any wallet on Market Edge, yours or another person's. Shares and other holdings bought on the trading page cannot be sent.</p>
          </Panel>
        </div>
        <Panel title="Transfers">
          <State empty={!s.transfers.length && "No transfers yet."}>
            <div className="scroll"><table>
              <thead><tr><th>Time</th><th></th><th>Amount</th><th>Other wallet</th><th>Note</th></tr></thead>
              <tbody>{s.transfers.map((t: any, i: number) => <tr key={i}><td>{new Date(t.at).toLocaleString()}</td>
                <td className={t.direction === "out" ? "down" : "up"}>{t.direction === "out" ? "Sent" : "Received"}</td>
                <td>{money(t.amount)} {t.asset}</td><td title={t.other}>…{t.other.slice(-10)}</td><td>{t.note}</td></tr>)}</tbody>
            </table></div>
          </State>
        </Panel>
      </>}
    </State>
  );
}

export default function WalletPage() {
  return (
    <>
      <Title sub="Hold and send demo money and tokens">Wallet</Title>
      <div className="banner">DEMO. Balances are records on Market Edge with no value. This is not a blockchain and nothing can be withdrawn.</div>
      <SimAccount any label="Wallet">{(id) => <Wallet account={id} />}</SimAccount>
      <p className="muted">You can open up to 10 wallets: create another account on the Paper Trading page.</p>
      <Panel title="Real money mode">
        <p>Not available. <a href="/real">See what it needs.</a> Market Edge cannot accept, hold or send real money or real crypto assets. Before it could, it would need at least:</p>
        <ul>
          <li>a licence for each activity (in Kenya, under the Virtual Asset Service Providers Act, 2025)</li>
          <li>a licensed custody and wallet arrangement, and payment partners for deposits and withdrawals</li>
          <li>identity checks and anti-money-laundering monitoring</li>
          <li>an independent security audit, and legal advice</li>
        </ul>
      </Panel>
    </>
  );
}
