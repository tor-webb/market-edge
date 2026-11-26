"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { Panel } from "@/components/ui";

export default function Login() {
  const [register, setRegister] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true); setError("");
    const f = new FormData(e.currentTarget);
    try {
      await api(`/auth/${register ? "register" : "login"}`, "POST", { email: f.get("email"), password: f.get("password") });
      window.location.href = "/dashboard";
    } catch (err) { setError((err as Error).message); setBusy(false); }
  }

  return (
    <div className="narrow">
      <Panel title={register ? "Create account" : "Sign in"}>
        <form onSubmit={submit}>
          <label>Email<input name="email" type="email" required autoComplete="email" /></label>
          <label>Password (at least 10 characters)
            <input name="password" type="password" required minLength={10} autoComplete={register ? "new-password" : "current-password"} />
          </label>
          {error && <p className="error" role="alert">{error}</p>}
          <button disabled={busy}>{register ? "Create account" : "Sign in"}</button>
        </form>
        <p><button className="ghost" onClick={() => { setRegister(!register); setError(""); }}>
          {register ? "I already have an account" : "New here? Create an account"}
        </button></p>
      </Panel>
    </div>
  );
}
