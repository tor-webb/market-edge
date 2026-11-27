"use client";
import Link from "next/link";
import { useState } from "react";
import { api } from "@/lib/api";
import { Panel } from "@/components/ui";

export default function Reset() {
  const [message, setMessage] = useState({ text: "", bad: false });
  const [done, setDone] = useState(false);
  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    try {
      await api("/auth/reset-password", "POST", {
        token: window.location.hash.slice(1), password: new FormData(e.currentTarget).get("password"),
      });
      setDone(true); setMessage({ text: "Password changed. All devices were signed out.", bad: false });
    } catch (err) { setMessage({ text: (err as Error).message, bad: true }); }
  }
  return (
    <div className="narrow">
      <Panel title="Choose a new password">
        {!done && (
          <form onSubmit={submit}>
            <label>New password (at least 10 characters)<input name="password" type="password" required minLength={10} autoComplete="new-password" /></label>
            <button>Change password</button>
          </form>
        )}
        {message.text && <p className={message.bad ? "error" : "up"} role="status">{message.text}</p>}
        <p><Link href="/login">Go to sign in</Link></p>
      </Panel>
    </div>
  );
}
