import { useCallback, useRef, useState } from "react";

import { streamChat, type CitationEvent } from "./api";

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  citations: CitationEvent[];
  error: string | null;
  pending: boolean;
}

const newId = (): string =>
  typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : Math.random().toString(36).slice(2);

export default function App() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const sessionId = useRef<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const patch = useCallback((id: string, update: Partial<ChatMessage>) => {
    setMessages((current) =>
      current.map((message) => (message.id === id ? { ...message, ...update } : message)),
    );
  }, []);

  const send = useCallback(async () => {
    const text = input.trim();
    if (!text || busy) return;

    const assistantId = newId();
    setInput("");
    setBusy(true);
    setMessages((current) => [
      ...current,
      { id: newId(), role: "user", text, citations: [], error: null, pending: false },
      { id: assistantId, role: "assistant", text: "", citations: [], error: null, pending: true },
    ]);

    const controller = new AbortController();
    abortRef.current = controller;
    let answer = "";
    const citations: CitationEvent[] = [];

    try {
      const stream = streamChat(
        sessionId.current
          ? { text, session_id: sessionId.current }
          : { text },
        controller.signal,
      );

      for await (const event of stream) {
        switch (event.type) {
          case "token":
            answer += event.text;
            patch(assistantId, { text: answer });
            break;
          case "citation":
            citations.push(event);
            patch(assistantId, { citations: [...citations] });
            break;
          case "done":
            sessionId.current = event.session_id;
            break;
          case "error":
            patch(assistantId, { error: event.message });
            break;
          case "action":
          case "handoff":
            break;
        }
      }
    } catch (error) {
      patch(assistantId, {
        error: error instanceof Error ? error.message : "Error desconocido",
      });
    } finally {
      patch(assistantId, { pending: false });
      setBusy(false);
      abortRef.current = null;
    }
  }, [busy, input, patch]);

  return (
    <main className="app">
      <header className="header">
        <h1>Pase</h1>
        <p className="subtitle">
          Cada respuesta con su fuente. Lo que no está en la carta, no sale.
        </p>
      </header>

      <section className="chat" aria-live="polite">
        {messages.length === 0 && (
          <p className="empty">
            Prueba con «¿Tenéis terraza?» o «¿Qué alérgenos tiene el tiramisú?».
          </p>
        )}

        {messages.map((message) => (
          <article key={message.id} className={`bubble ${message.role}`}>
            <p>{message.text || (message.pending ? "…" : "")}</p>

            {message.citations.length > 0 && (
              <ul className="citations">
                {message.citations.map((citation) => (
                  <li
                    key={citation.chunk_id}
                    title={citation.snippet ?? undefined}
                    className="citation"
                  >
                    <span className="cite-badge">Fuente</span>{" "}
                    <strong>{citation.source}</strong>
                    {citation.section ? ` · ${citation.section}` : ""}
                    {citation.snippet && (
                      <span className="cite-snippet">{citation.snippet}</span>
                    )}
                  </li>
                ))}
              </ul>
            )}

            {message.error && <p className="error">{message.error}</p>}
          </article>
        ))}
      </section>

      <form
        className="composer"
        onSubmit={(event) => {
          event.preventDefault();
          void send();
        }}
      >
        <input
          value={input}
          onChange={(event) => setInput(event.target.value)}
          placeholder="Escribe tu pregunta…"
          maxLength={2000}
          disabled={busy}
          autoFocus
        />
        <button type="submit" disabled={busy || input.trim().length === 0}>
          {busy ? "…" : "Enviar"}
        </button>
      </form>
    </main>
  );
}
