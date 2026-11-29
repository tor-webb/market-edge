"use client";
import { useState } from "react";
import { api, useApi } from "@/lib/api";
import { Panel, State, Title } from "@/components/ui";

type Status = { enabled: boolean; status: "none" | "pending" | "approved" | "rejected"; reason: string };

/** Shrink and re-encode in the browser so uploads are small and carry no photo metadata. */
async function toJpeg(file: File): Promise<string> {
  const image = await createImageBitmap(file, { imageOrientation: "from-image" });
  const scale = Math.min(1, 1600 / Math.max(image.width, image.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(image.width * scale);
  canvas.height = Math.round(image.height * scale);
  canvas.getContext("2d")!.drawImage(image, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL("image/jpeg", 0.85).split(",")[1];
}

export default function Identity() {
  const status = useApi<Status>("/identity");
  const [message, setMessage] = useState({ text: "", bad: false });
  const [busy, setBusy] = useState(false);
  const [names, setNames] = useState<Record<string, string>>({});

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true); setMessage({ text: "", bad: false });
    try {
      let images: string[];
      try { images = await Promise.all([toJpeg(f.get("id") as File), toJpeg(f.get("selfie") as File)]); }
      catch { throw new Error("One of those files could not be read as a photo. Use JPEG or PNG."); }
      await api("/identity", "POST", { consent: f.get("consent") === "on", id_image: images[0], selfie_image: images[1] });
      setMessage({ text: "Sent for review.", bad: false });
    } catch (err) { setMessage({ text: (err as Error).message, bad: true }); }
    setBusy(false);
    status.reload();
  }

  const s = status.data;
  const drop = (name: string, title: string, help: string, capture?: "user" | "environment") => (
    <label className="drop">
      <b>{title}</b><span>{help}</span>
      <input name={name} type="file" accept="image/jpeg,image/png" capture={capture} required
        onChange={(e) => setNames({ ...names, [name]: e.target.files?.[0]?.name ?? "" })} />
      {names[name] && <span className="up">Chosen: {names[name]}</span>}
    </label>
  );

  return (
    <>
      <Title sub="Needed before any future live trading. Not needed for paper trading.">Verify identity</Title>
      {message.text && <p className={message.bad ? "error" : "up"} role="status">{message.text}</p>}
      <State error={status.error} loading={!s}>
        {s && !s.enabled && <Panel title="Not available"><p>Identity verification is not enabled on this server. Nothing is being collected.</p></Panel>}
        {s?.enabled && (s.status === "pending" || s.status === "approved") && (
          <Panel title={s.status === "pending" ? "Waiting for review" : "Verified"}>
            <p>{s.status === "pending" ? "A person will compare your photos. This is not automatic." : "A reviewer approved your documents."}</p>
            <button className="ghost" onClick={async () => {
              if (!window.confirm("Delete your ID photo, selfie and verification result?")) return;
              try { await api("/identity", "DELETE"); setMessage({ text: "Deleted.", bad: false }); }
              catch (err) { setMessage({ text: (err as Error).message, bad: true }); }
              status.reload();
            }}>Delete my documents</button>
          </Panel>
        )}
        {s?.enabled && (s.status === "none" || s.status === "rejected") && (
          <Panel title="Send your ID and a selfie">
            {s.status === "rejected" && <p className="error">Not accepted: {s.reason}</p>}
            <form onSubmit={submit}>
              <div className="grid">
                {drop("id", "Photo of your ID", "National ID or passport photo page. All corners visible, no glare.", "environment")}
                {drop("selfie", "Selfie", "Your face, well lit, without hat or sunglasses.", "user")}
              </div>
              <p className="muted">Your photos are encrypted, seen only by authorised reviewers and used only to confirm who you are. You can delete them here at any time.</p>
              <label className="check"><input type="checkbox" name="consent" required /> I agree to Market Edge collecting and storing these photos for that purpose.</label>
              <button disabled={busy}>{busy ? "Sending…" : "Send for review"}</button>
            </form>
          </Panel>
        )}
      </State>
    </>
  );
}
