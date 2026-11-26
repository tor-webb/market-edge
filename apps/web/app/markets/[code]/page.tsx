"use client";
import { useParams } from "next/navigation";
import { Exchange, Instrument, useApi } from "@/lib/api";
import InstrumentTable from "@/components/InstrumentTable";
import { Panel, State, Title } from "@/components/ui";

export default function ExchangePage() {
  const { code } = useParams<{ code: string }>();
  const exchanges = useApi<Exchange[]>("/exchanges");
  const items = useApi<Instrument[]>(`/instruments?exchange=${encodeURIComponent(code)}`);
  const watch = useApi<Instrument[]>("/watchlist");
  const e = exchanges.data?.find((x) => x.code === code);
  if (!e) return <State error={exchanges.error} loading={!exchanges.data} empty="Exchange not found." />;
  const facts = [["Country", e.country], ["Currency", e.currency], ["Timezone", e.timezone],
    ["Market data", "Not configured"], ["Live execution", "Unavailable"],
    ["Trading hours, holidays, settlement", "Not yet verified"]];
  return (
    <>
      <Title sub={e.region}>{e.name}</Title>
      <Panel title="Exchange details">
        <table><tbody>{facts.map(([k, v]) => <tr key={k}><th>{k}</th><td>{v}</td></tr>)}</tbody></table>
      </Panel>
      <Panel title="Registered instruments">
        <State error={items.error} loading={!items.data} empty={items.data?.length === 0 && "None yet. You can add your own on the Instruments page."}>
          <InstrumentTable items={items.data ?? []} watched={new Set(watch.data?.map((i) => i.id))} onChange={watch.reload} />
        </State>
      </Panel>
    </>
  );
}
