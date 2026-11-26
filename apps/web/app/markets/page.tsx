"use client";
import Link from "next/link";
import { Exchange, useApi } from "@/lib/api";
import { Panel, State, Title } from "@/components/ui";

export default function Markets() {
  const { data, error } = useApi<Exchange[]>("/exchanges");
  const regions = [...new Set(data?.map((e) => e.region))];
  return (
    <>
      <Title sub="African and international exchanges">Global Markets</Title>
      <State error={error} loading={!data}>
        <div className="grid">
          {regions.map((region) => (
            <Panel key={region} title={region}>
              <div className="scroll"><table>
                <thead><tr><th>Exchange</th><th>Currency</th><th>Data</th></tr></thead>
                <tbody>{data?.filter((e) => e.region === region).map((e) => (
                  <tr key={e.code}>
                    <td style={{ whiteSpace: "normal" }}><Link href={`/markets/${e.code}`}>{e.name}</Link><div className="muted">{e.country}</div></td>
                    <td>{e.currency}</td><td className="muted">Not configured</td>
                  </tr>
                ))}</tbody>
              </table></div>
            </Panel>
          ))}
        </div>
      </State>
    </>
  );
}
