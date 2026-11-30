"use client";
import { useRef, useState } from "react";

export const money = (v: string | number) => Number(v).toLocaleString(undefined, { maximumFractionDigits: 8 });

/** Runs one request at a time and keeps an idempotency key until the server accepts it. */
export function useAction(after: () => Promise<unknown>) {
  const [message, setMessage] = useState({ text: "", bad: false });
  const [busy, setBusy] = useState(false);
  const key = useRef("");
  async function run(action: (idempotencyKey: string) => Promise<string>) {
    setBusy(true);
    key.current ||= crypto.randomUUID?.() ?? `${Date.now()}-${Math.random()}`;
    let ok = false;
    try { setMessage({ text: await action(key.current), bad: false }); key.current = ""; ok = true; }
    catch (e) { setMessage({ text: (e as Error).message, bad: true }); }
    await after();
    setBusy(false);
    return ok;
  }
  const forget = () => { key.current = ""; };
  return { message, busy, run, forget };
}
