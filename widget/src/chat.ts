/** Contrato del backend y parser SSE — versión widget.
 *
 * Copia deliberada de `web/src/api.ts` (el "embrión" de packages/contract):
 * el widget reutiliza exactamente el mismo parser, sin React. Cuando el
 * paquete compartido se materialice, ambos consumidores importarán de ahí —
 * el test de paridad de parser vigila que las copias no diverjan.
 */

export type Locale = "es" | "en";

export interface TokenEvent {
  type: "token";
  text: string;
}

export interface CitationEvent {
  type: "citation";
  chunk_id: string;
  source: string;
  section?: string | null;
  snippet?: string | null;
}

export interface ActionEvent {
  type: "action";
  kind: "booking_link" | "contact";
  label: string;
  url?: string | null;
}

export interface HandoffEvent {
  type: "handoff";
  reason: string;
  contact_label?: string | null;
  contact_url?: string | null;
}

export interface DoneEvent {
  type: "done";
  message_id: string;
  trace_id: string;
  session_id: string;
}

export interface ErrorEvent {
  type: "error";
  code: string;
  message: string;
  trace_id: string;
}

export type ChatEvent =
  | TokenEvent
  | CitationEvent
  | ActionEvent
  | HandoffEvent
  | DoneEvent
  | ErrorEvent;

export interface ChatRequest {
  text: string;
  session_id?: string;
  locale?: Locale;
}

export interface ParsedSse {
  events: ChatEvent[];
  rest: string;
}

/** Extrae eventos completos de un buffer SSE y devuelve el resto incompleto. */
export function parseSseChunk(buffer: string): ParsedSse {
  const normalized = buffer.replace(/\r\n/g, "\n");
  const blocks = normalized.split("\n\n");
  const rest = blocks.pop() ?? "";
  const events: ChatEvent[] = [];

  for (const block of blocks) {
    let eventName: string | null = null;
    const dataLines: string[] = [];

    for (const line of block.split("\n")) {
      if (line.startsWith("event:")) {
        eventName = line.slice("event:".length).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice("data:".length).trim());
      }
    }

    if (dataLines.length === 0) continue;

    try {
      const payload = JSON.parse(dataLines.join("\n")) as ChatEvent;
      const type = eventName ?? payload.type;
      if (type !== payload.type) continue;
      events.push(payload);
    } catch {
      // Un bloque corrupto no debe romper el stream completo.
      continue;
    }
  }

  return { events, rest };
}

/** Consume {apiUrl} con POST SSE y entrega eventos conforme llegan. */
export async function* streamChat(
  apiUrl: string,
  request: ChatRequest,
  signal?: AbortSignal,
): AsyncGenerator<ChatEvent> {
  const response = await fetch(apiUrl, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request),
    signal,
  });

  if (!response.ok || !response.body) {
    throw new Error(`El asistente no está disponible (${response.status})`);
  }

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;

    const parsed = parseSseChunk(buffer);
    buffer = parsed.rest;
    for (const event of parsed.events) {
      yield event;
    }
  }
}
