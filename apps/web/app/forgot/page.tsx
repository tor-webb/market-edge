"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { Panel } from "@/components/ui";

export default function Forgot() {
  const [message, setMessage] = useState({ text: "", bad: false });
  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    try {
      await api("/auth/forgot-password", "POST", { email: new FormData(e.currentTarget).get("email") });
      setMessage({ text: "If that email has an account, a reset link is on its way. It lasts 30 minutes.", bad: false });
    } catch (err) { setMessage({ text: (err as Error).message, bad: true }); }
  }
  return (
    <div className="narrow">
      <Panel title="Reset your password">
        <form onSubmit={submit}>
          <label>Email<input name="email" type="email" required autoComplete="email" /></label>
          <button>Send reset link</button>
        </form>
        {message.text && <p className={message.bad ? "error" : "up"} role="status">{message.text}</p>}
      </Panel>
    </div>
  );
}
