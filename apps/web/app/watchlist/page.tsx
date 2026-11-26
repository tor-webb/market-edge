"use client";
import { Instrument, useApi } from "@/lib/api";
import InstrumentTable from "@/components/InstrumentTable";
import { Panel, State, Title } from "@/components/ui";

export default function Watchlist() {
  const watch = useApi<Instrument[]>("/watchlist");
  return (
    <>
      <Title sub="Instruments you follow">Watchlist</Title>
      <Panel title="Watched">
        <State error={watch.error} loading={!watch.data} empty={watch.data?.length === 0 && "Nothing watched yet. Use Watch on the Instruments page."}>
          <InstrumentTable items={watch.data ?? []} watched={new Set(watch.data?.map((i) => i.id))} onChange={watch.reload} />
        </State>
      </Panel>
    </>
  );
}
