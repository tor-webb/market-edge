"use client";
import Link from "next/link";
import { useState } from "react";
import { api } from "@/lib/api";
import { Panel } from "@/components/ui";

export default function Verify() {
  const [message, setMessage] = useState({ text: "", bad: false });
  // A button, not an automatic call, so email link scanners cannot use up the token.
  async function confirm() {
    try {
      await api("/auth/verify", "POST", { token: window.location.hash.slice(1) });
      setMessage({ text: "Email confirmed.", bad: false });
    } catch (err) {
      const text = (err as Error).message;
      setMessage({ text: text === "Sign in required" ? "Sign in first, then open the email link again." : text, bad: true });
    }
  }
  return (
    <div className="narrow">
      <Panel title="Confirm your email">
        <button onClick={confirm}>Confirm email</button>
        {message.text && <p className={message.bad ? "error" : "up"} role="status">{message.text}</p>}
        <p><Link href="/dashboard">Go to dashboard</Link></p>
      </Panel>
    </div>
  );
}
