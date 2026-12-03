"use client";
import { api, useApi } from "@/lib/api";
import { money, useAction } from "@/lib/useAction";
import { SimAccount } from "@/components/SimAccount";
import { Panel, State, Title } from "@/components/ui";

function Launch({ account }: { account: string }) {
  const list = useApi<{ tokens: any[] }>("/wallet/tokens");
  const { message, busy, run } = useAction(list.reload);
  return (
    <>
      {message.text && <p className={message.bad ? "error" : "up"} role="status">{message.text}</p>}
      <Panel title="Launch a demo token">
        <form onSubmit={async (e) => {
          e.preventDefault();
          const form = e.currentTarget;
          const f = Object.fromEntries(new FormData(form)) as Record<string, string>;
          if (await run(async () => {
            const symbol = f.symbol.toUpperCase();
            await api(`/wallet/${account}/tokens`, "POST", {
              symbol, name: f.name, supply: Number(f.supply), staking_percent: f.staking_percent || "0",
            });
            return `${symbol} launched. The whole supply is in the selected wallet.`;
          })) form.reset();
        }}>
          <div className="row">
            <label>Symbol (4 to 8)<input name="symbol" required pattern="[A-Za-z][A-Za-z0-9]{3,7}" maxLength={8} size={10} /></label>
            <label>Token name<input name="name" required minLength={2} maxLength={40} /></label>
            <label>Total supply<input name="supply" type="number" min="1" max="1000000000000" step="1" required /></label>
            <label>Staking reward % a year<input name="staking_percent" type="number" min="0" max="20" step="0.01" placeholder="0" /></label>
          </div>
          <div className="row"><button disabled={busy}>Launch demo token</button></div>
        </form>
        <p className="muted">Up to 5 tokens each. The supply is fixed at launch, except that staking rewards add new units. A demo token has no price and cannot be bought, sold or listed; you can send it between wallets and stake it. It is not an offer of any investment.</p>
      </Panel>
      <Panel title="Demo tokens on Market Edge">
        <State error={list.error} loading={!list.data} empty={list.data?.tokens.length === 0 && "No tokens yet."}>
          <div className="scroll"><table>
            <thead><tr><th>Symbol</th><th>Name</th><th className="num">Launch supply</th><th className="num">Staking a year</th><th></th></tr></thead>
            <tbody>{list.data?.tokens.map((t) => <tr key={t.symbol}><td><b>{t.symbol}</b></td><td>{t.name}</td>
              <td className="num">{t.platform ? "Granted" : money(t.supply)}</td><td className="num">{Number(t.staking_rate) ? `${money(Number(t.staking_rate) * 100)}%` : "None"}</td>
              <td>{t.mine && <span className="tag">Yours</span>}{t.platform && <span className="tag">Platform</span>}</td></tr>)}</tbody>
          </table></div>
        </State>
      </Panel>
    </>
  );
}

export default function Launchpad() {
  return (
    <>
      <Title sub="Make a practice token and try sending and staking it">Launch tokens</Title>
      <div className="banner">DEMO ONLY. Tokens exist only in Market Edge. They are not on any blockchain, have no value and are made by users, not checked or backed by anyone.</div>
      <SimAccount any label="Wallet">{(id) => <Launch account={id} />}</SimAccount>
    </>
  );
}
