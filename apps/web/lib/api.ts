"use client";
import { useCallback, useEffect, useRef, useState } from "react";

export const BRAND = "Market Edge";

export type Instrument = {
  id: string; asset_class: string; symbol: string; name: string;
  exchange_code: string | null; currency: string; price_multiplier: string; custom: boolean;
};
export type Exchange = {
  code: string; name: string; country: string; region: string; currency: string;
  timezone: string; data_status: string; execution_status: string;
};
export const ASSET_CLASSES = ["equity", "forex", "crypto", "etf", "fund", "bond", "commodity"];

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

export async function api<T = any>(path: string, method = "GET", body?: unknown): Promise<T> {
  const res = await fetch(`/api/v1${path}`, {
    method,
    headers: { "X-Requested-With": "market-edge", ...(body ? { "Content-Type": "application/json" } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    const detail = (await res.json().catch(() => null))?.detail;
    const message = Array.isArray(detail)
      ? detail.map((d: any) => `${d.loc?.at(-1)}: ${d.msg}`).join("; ")
      : detail || "The server could not be reached. Try again.";
    throw new ApiError(res.status, message);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

/** Load data from the API; sends signed-out users to the sign-in page. */
export function useApi<T>(path: string | null) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState("");
  const latest = useRef(0);
  const reload = useCallback(async () => {
    // Only the newest request may update the screen; a slower, older answer is dropped.
    const request = ++latest.current;
    if (!path) return;
    try {
      const result = await api<T>(path);
      if (request !== latest.current) return;
      setData(result);
      setError("");
    } catch (e) {
      if (request !== latest.current) return;
      if (e instanceof ApiError && e.status === 401) window.location.href = "/login";
      else setError((e as Error).message);
    }
  }, [path]);
  useEffect(() => { setData(undefined); setError(""); reload(); }, [reload]);
  return { data, error, reload };
}
