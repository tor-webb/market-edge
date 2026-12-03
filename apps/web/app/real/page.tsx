"use client";
import Link from "next/link";
import { useApi } from "@/lib/api";
import { Panel, State, Title } from "@/components/ui";

export default function Real() {
  const mode = useApi<{ real_enabled: boolean; demo_start_usd: string }>("/wallet/mode");
  return (
    <>
      <Title sub="Not available yet">Real mode</Title>
      <div className="banner">LOCKED. Market Edge cannot take, hold or send real money or real crypto assets. Demo mode is the only mode.</div>
      <State error={mode.error} loading={!mode.data}>
        <div className="grid">
          <Panel title="Demo mode (active)">
            <p>Every new wallet starts with {Number(mode.data?.demo_start_usd).toLocaleString()} virtual USD and 100 MEDGE demo tokens. Nothing in demo mode has value, and demo and real balances will never be mixed.</p>
            <Link href="/wallet" className="primary button">Open demo wallet</Link>
          </Panel>
          <Panel title="What real mode needs first">
            <ul>
              <li>A licence for each activity: in Kenya, from the CBK or CMA under the Virtual Asset Service Providers Act, 2025</li>
              <li>A licensed custodian to hold customer funds</li>
              <li>A payment partner for deposits and withdrawals</li>
              <li>Identity and anti-money-laundering checks</li>
              <li>A security audit and legal advice</li>
            </ul>
            <p className="muted">None of these exists yet. Until they do, this screen stays locked.</p>
          </Panel>
        </div>
        <Panel title="MEDGE, the Market Edge demo token">
          <p>MEDGE is a demo token every wallet receives 100 of, and can be staked at 8% a year (invented). It has no price, is not on any blockchain and gives no fee discount or other benefit yet. It is not related to any real coin.</p>
        </Panel>
      </State>
    </>
  );
}
