/** El chat de Pase embebido en Shadow DOM (fase 5). */

import { useCallback, useRef, useState } from "preact/hooks";

import { streamChat, type ActionEvent, type CitationEvent, type HandoffEvent } from "./chat";

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  citations: CitationEvent[];
  action: ActionEvent | null;
  handoff: HandoffEvent | null;
  error: string | null;
  pending: boolean;
}

const newId = (): string =>
  typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : Math.random().toString(36).slice(2);

export interface WidgetOptions {
  apiUrl: string;
  compact: boolean;
  side?: "left" | "right";
}

export function ChatPanel({ apiUrl, compact, side = "right" }: WidgetOptions) {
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
      {
        id: newId(),
        role: "user",
        text,
        citations: [],
        action: null,
        handoff: null,
        error: null,
        pending: false,
      },
      {
        id: assistantId,
        role: "assistant",
        text: "",
        citations: [],
        action: null,
        handoff: null,
        error: null,
        pending: true,
      },
    ]);

    const controller = new AbortController();
    abortRef.current = controller;
    let answer = "";
    const citations: CitationEvent[] = [];

    try {
      const stream = streamChat(
        apiUrl,
        sessionId.current ? { text, session_id: sessionId.current } : { text },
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
            patch(assistantId, { action: event });
            break;
          case "handoff":
            patch(assistantId, { handoff: event });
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
  }, [apiUrl, busy, input, patch]);

  return (
    <div class={`pase-panel pase-${side}${compact ? " pase-compact" : ""}`}>
      <header class="pase-header">
        <strong>Pase</strong>
        <span class="pase-tagline">Lo que no está en la carta, no sale</span>
        {/* Transparencia IA (RGPD, fase 6): siempre visible en el header. */}
        <em class="pase-ai-badge">IA</em>
      </header>

      <section class="pase-messages" aria-live="polite">
        {messages.length === 0 && (
          <p class="pase-empty">
            Prueba con «¿Tenéis terraza?» o «mesa para 2 el viernes a las 21».
          </p>
        )}
        {messages.map((message) => (
          <article class={`pase-bubble ${message.role}`}>
            <p>{message.text || (message.pending ? "…" : "")}</p>
            {message.action?.url && (
              <a class="pase-booking" href={message.action.url} target="_blank" rel="noopener noreferrer">
                {message.action.label}
              </a>
            )}
            {message.handoff && (
              <p class="pase-handoff">
                {message.handoff.contact_label ?? "Te paso con una persona del restaurante."}
                {message.handoff.contact_url ? (
                  <>
                    {" "}
                    <a href={message.handoff.contact_url}>Contacto</a>
                  </>
                ) : null}
              </p>
            )}
            {message.citations.length > 0 && (
              <ul class="pase-citations">
                {message.citations.map((citation) => (
                  <li class="pase-citation" title={citation.snippet ?? undefined}>
                    <span class="pase-cite-badge">Fuente</span> <strong>{citation.source}</strong>
                    {citation.section ? ` · ${citation.section}` : ""}
                  </li>
                ))}
              </ul>
            )}
            {message.error && <p class="pase-error">{message.error}</p>}
          </article>
        ))}
      </section>

      <form
        class="pase-composer"
        onSubmit={(event) => {
          event.preventDefault();
          void send();
        }}
      >
        <input
          value={input}
          onInput={(event) => setInput((event.target as HTMLInputElement).value)}
          placeholder="Escribe tu pregunta…"
          maxLength={2000}
          disabled={busy}
        />
        <button type="submit" disabled={busy || input.trim().length === 0}>
          {busy ? "…" : "Enviar"}
        </button>
      </form>

      <footer class="pase-footer">
        <span class="pase-ai-disclosure">Soy un asistente de IA del restaurante.</span>
        <a class="pase-privacy" href="/api/privacy" target="_blank" rel="noreferrer">
          Privacidad
        </a>
      </footer>
    </div>
  );
}
