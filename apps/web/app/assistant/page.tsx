"use client";
import { useEffect, useRef, useState } from "react";
import { api, useApi } from "@/lib/api";
import { Panel, State, Title } from "@/components/ui";

type Message = { role: "user" | "assistant"; content: string };

export default function Assistant() {
  const status = useApi<{ configured: boolean }>("/assistant");
  const [messages, setMessages] = useState<Message[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { end.current?.scrollIntoView({ block: "nearest" }); }, [messages, busy]);

  async function send(e: React.FormEvent) {
    e.preventDefault();
    const question = text.trim();
    if (!question || busy) return;
    const next: Message[] = [...messages, { role: "user", content: question }];
    setMessages(next); setText(""); setBusy(true); setError("");
    try {
      // Send the last 10 exchanges at most, always starting with a question.
      const { reply } = await api("/assistant", "POST", {
        messages: next.slice(-21).map((m) => ({ ...m, content: m.content.slice(0, 4000) })),
      });
      setMessages([...next, { role: "assistant", content: reply }]);
    } catch (err) {
      setMessages(messages); setText(question); setError((err as Error).message);
    }
    setBusy(false);
  }

  return (
    <>
      <Title sub="Ask about markets and how to use the app">AI Assistant</Title>
      <div className="banner">AI answers can be wrong and are not investment advice. What you type is sent to Anthropic, the AI provider. Do not include passwords or personal details.</div>
      <Panel title="Chat">
        <State error={status.error} loading={!status.data}>
          {status.data && !status.data.configured ? (
            <p className="muted">The assistant is not configured on this server. The owner needs to add an Anthropic API key (ANTHROPIC_API_KEY).</p>
          ) : (
            <>
              <div className="chat" aria-live="polite">
                {!messages.length && <p className="muted">Try: “What is the difference between a limit order and a stop order?”</p>}
                {messages.map((m, i) => <div key={i} className={`msg ${m.role}`}>{m.content}</div>)}
                {busy && <p className="muted">Thinking…</p>}
                <div ref={end} />
              </div>
              {error && <p className="error" role="alert">{error}</p>}
              <form onSubmit={send}>
                <label>Your question<textarea value={text} onChange={(e) => setText(e.target.value)} maxLength={4000} rows={3} required /></label>
                <div className="row"><button disabled={busy}>Send</button>
                  {!!messages.length && <button type="button" className="ghost" disabled={busy} onClick={() => setMessages([])}>Clear chat</button>}</div>
              </form>
            </>
          )}
        </State>
      </Panel>
    </>
  );
}
