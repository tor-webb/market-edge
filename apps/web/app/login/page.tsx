"use client";
import Link from "next/link";
import { useState } from "react";
import { api } from "@/lib/api";
import { Panel } from "@/components/ui";

export default function Login() {
  const [register, setRegister] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [needCode, setNeedCode] = useState(false);

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true); setError("");
    const f = new FormData(e.currentTarget);
    try {
      await api(`/auth/${register ? "register" : "login"}`, "POST", {
        email: f.get("email"), password: f.get("password"), code: f.get("code") ?? "",
      });
      window.location.href = "/dashboard";
    } catch (err) {
      const message = (err as Error).message;
      if (message.includes("two-step")) setNeedCode(true);
      setError(message); setBusy(false);
    }
  }

  return (
    <div className="narrow">
      <Panel title={register ? "Create account" : "Sign in"}>
        <form onSubmit={submit}>
          <label>Email<input name="email" type="email" required autoComplete="email" /></label>
          <label>Password (at least 10 characters)
            <input name="password" type="password" required minLength={10} autoComplete={register ? "new-password" : "current-password"} />
          </label>
          {needCode && !register && (
            <label>Two-step code (or a recovery code)<input name="code" required autoComplete="one-time-code" autoFocus /></label>
          )}
          {error && <p className="error" role="alert">{error}</p>}
          <button disabled={busy}>{register ? "Create account" : "Sign in"}</button>
        </form>
        <p><button className="ghost" onClick={() => { setRegister(!register); setError(""); setNeedCode(false); }}>
          {register ? "I already have an account" : "New here? Create an account"}
        </button></p>
        {!register && <p><Link href="/forgot">Forgot your password?</Link></p>}
      </Panel>
    </div>
  );
}
