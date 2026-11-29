"use client";
import { useState } from "react";
import { api, useApi } from "@/lib/api";
import { Panel, State, Title } from "@/components/ui";

type Row = { id: string; email: string; submitted_at: string };

export default function Admin() {
  const queue = useApi<Row[]>("/admin/identity");
  const [selected, setSelected] = useState<Row>();
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");

  async function decide(approve: boolean) {
    try {
      await api(`/admin/identity/${selected!.id}`, "POST", { approve, reason, submitted_at: selected!.submitted_at });
      setSelected(undefined); setReason(""); setError("");
    } catch (err) { setError((err as Error).message); }
    queue.reload();
  }

  return (
    <>
      <Title sub="Every view and decision is logged">Identity review</Title>
      <Panel title="Waiting">
        <State error={queue.error} loading={!queue.data} empty={queue.data?.length === 0 && "Nothing to review."}>
          <div className="scroll"><table><tbody>{queue.data?.map((r) => (
            <tr key={r.id}><td>{r.email}</td><td>{new Date(r.submitted_at).toLocaleString()}</td>
              <td className="actions"><button className="ghost" onClick={() => { setSelected(r); setReason(""); setError(""); }}>Review</button></td></tr>
          ))}</tbody></table></div>
        </State>
      </Panel>
      {selected && (
        <Panel title={selected.email}>
          <div className="grid">
            {["id", "selfie"].map((kind) => (
              // eslint-disable-next-line @next/next/no-img-element
              <img key={`${selected.id}${kind}`} className="doc" src={`/api/v1/admin/identity/${selected.id}/${kind}`} alt={kind === "id" ? "ID document" : "Selfie"} />
            ))}
          </div>
          <div className="row">
            <label>Reason (required to reject)<input value={reason} onChange={(e) => setReason(e.target.value)} maxLength={200} /></label>
            <button onClick={() => decide(true)}>Approve</button>
            <button className="ghost" onClick={() => decide(false)}>Reject</button>
          </div>
          {error && <p className="error" role="alert">{error}</p>}
        </Panel>
      )}
    </>
  );
}
