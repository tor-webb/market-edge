"use client";
import { useState } from "react";
import { api, useApi } from "@/lib/api";
import { Panel, State, Title } from "@/components/ui";

type Me = { email: string; email_verified: boolean; two_step: boolean; email_configured: boolean; two_step_available: boolean; email_codes: boolean };
type Session = { id: string; user_agent: string; created_at: string; current: boolean };

export default function Account() {
  const me = useApi<Me>("/auth/me");
  const sessions = useApi<Session[]>("/auth/sessions");
  const [message, setMessage] = useState({ text: "", bad: false });
  const [setup, setSetup] = useState<{ secret: string; uri: string }>();
  const [codes, setCodes] = useState<string[]>();
  const [password, setPassword] = useState("");

  async function run(action: () => Promise<string>) {
    try { setMessage({ text: await action(), bad: false }); }
    catch (err) { setMessage({ text: (err as Error).message, bad: true }); }
    await Promise.all([me.reload(), sessions.reload()]);
  }
  function form(action: (f: Record<string, string>) => Promise<string>) {
    return (e: React.FormEvent<HTMLFormElement>) => {
      e.preventDefault();
      const element = e.currentTarget;
      const f = Object.fromEntries(new FormData(element)) as Record<string, string>;
      run(async () => { const text = await action(f); element.reset(); return text; });
    };
  }
  const passwordField = (
    <label>Current password<input name="password" type="password" required minLength={10} autoComplete="current-password" /></label>
  );

  const u = me.data;
  return (
    <>
      <Title sub="Security and sign-in">Account</Title>
      {message.text && <p className={message.bad ? "error" : "up"} role="status">{message.text}</p>}
      <State error={me.error} loading={!u}>
        {u && (
          <div className="grid">
            <Panel title="Email">
              <p>{u.email} <span className="tag">{u.email_verified ? "confirmed" : "not confirmed"}</span></p>
              {!u.email_configured && <p className="muted">Email is not configured on this server, so confirmation and password reset are unavailable.</p>}
              {u.email_configured && !u.email_verified && (
                <button onClick={() => run(async () => { await api("/auth/verification", "POST"); return "Confirmation email requested."; })}>Send confirmation email</button>
              )}
            </Panel>

            <Panel title="Two-step login">
              <p>Authenticator app: <b>{u.two_step ? "On" : "Off"}</b></p>
              {u.email_codes && !u.two_step && <p className="muted">A code is emailed to you at each sign-in. An authenticator app is stronger and replaces the emailed code.</p>}
              {!u.two_step_available && <p className="muted">Not configured on this server (SECRET_KEY).</p>}
              {u.two_step_available && u.email_configured && !u.email_verified && !u.two_step && <p className="muted">Confirm your email first.</p>}
              {u.two_step_available && (u.email_verified || !u.email_configured) && !u.two_step && !setup && (
                <form className="row" onSubmit={form(async (f) => {
                  setSetup(await api("/auth/two-step/setup", "POST", f)); setPassword(f.password); setCodes(undefined);
                  return "Add the key to your authenticator app, then enter its code.";
                })}>{passwordField}<button>Set up</button></form>
              )}
              {setup && !u.two_step && (
                <>
                  <p>Setup key: <code data-testid="secret" style={{ wordBreak: "break-all" }}>{setup.secret}</code></p>
                  <p><a href={setup.uri}>Open in an authenticator app on this device</a></p>
                  <form className="row" onSubmit={form(async (f) => {
                    const result = await api("/auth/two-step/enable", "POST", { password, code: f.code });
                    setCodes(result.recovery_codes); setSetup(undefined); setPassword("");
                    return "Two-step login is on.";
                  })}>
                    <label>6-digit code<input name="code" required inputMode="numeric" autoComplete="one-time-code" /></label>
                    <button>Turn on</button>
                  </form>
                </>
              )}
              {codes && (
                <>
                  <p><b>Save these recovery codes now. They are shown once.</b> Each works one time if you lose your phone.</p>
                  <ul data-testid="recovery">{codes.map((c) => <li key={c}><code>{c}</code></li>)}</ul>
                </>
              )}
              {u.two_step && (
                <form className="row" onSubmit={form(async (f) => {
                  await api("/auth/two-step/disable", "POST", f); setCodes(undefined); return "Two-step login is off.";
                })}>
                  {passwordField}
                  <label>Code or recovery code<input name="code" required autoComplete="one-time-code" /></label>
                  <button className="ghost">Turn off</button>
                </form>
              )}
            </Panel>

            <Panel title="Change password">
              <form className="row" onSubmit={form(async (f) => {
                await api("/auth/change-password", "POST", f); return "Password changed. Other devices were signed out.";
              })}>
                {passwordField}
                <label>New password<input name="new_password" type="password" required minLength={10} autoComplete="new-password" /></label>
                <button>Change</button>
              </form>
            </Panel>
          </div>
        )}
        <Panel title="Signed-in devices">
          <State error={sessions.error} loading={!sessions.data}>
            <div className="scroll"><table><thead><tr><th>Signed in</th><th>Device</th><th></th></tr></thead>
              <tbody>{sessions.data?.map((s) => (
                <tr key={s.id}>
                  <td>{new Date(s.created_at).toLocaleString()}</td>
                  <td style={{ whiteSpace: "normal" }}>{s.user_agent || "Unknown"}</td>
                  <td className="actions">{s.current ? <span className="tag">this device</span> : (
                    <button className="ghost" onClick={() => run(async () => { await api(`/auth/sessions/${s.id}`, "DELETE"); return "Device signed out."; })}>Sign out</button>
                  )}</td>
                </tr>
              ))}</tbody></table></div>
          </State>
        </Panel>
      </State>
    </>
  );
}
