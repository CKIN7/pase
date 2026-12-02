/** El parser del widget debe comportarse idéntico al de la web (contrato). */

import { describe, expect, it } from "vitest";

import { parseSseChunk } from "./chat";

describe("parseSseChunk (widget)", () => {
  it("extrae un token completo y conserva el bloque incompleto", () => {
    const buffer = 'event: token\ndata: {"type":"token","text":"Hola"}\n\nevent: token\ndata: {"type":"to';
    const parsed = parseSseChunk(buffer);

    expect(parsed.events).toEqual([{ type: "token", text: "Hola" }]);
    expect(parsed.rest).toBe('event: token\ndata: {"type":"to');
  });

  it("resiste CRLF y bloques corruptos sin romper el stream", () => {
    const buffer =
      'event: citation\r\ndata: {"type":"citation","chunk_id":"c1","source":"menu.md"}\r\n\r\nevent: token\r\ndata: no-es-json\r\n\r\nevent: done\r\ndata: {"type":"done","message_id":"m","trace_id":"t","session_id":"s"}\n\n';
    const parsed = parseSseChunk(buffer);

    expect(parsed.events).toEqual([
      {
        type: "citation",
        chunk_id: "c1",
        source: "menu.md",
        section: undefined,
        snippet: undefined,
      },
      { type: "done", message_id: "m", trace_id: "t", session_id: "s" },
    ]);
    expect(parsed.rest).toBe("");
  });

  it("descarta eventos cuyo nombre no coincide con el payload", () => {
    const buffer = 'event: token\ndata: {"type":"error","code":"x","message":"m","trace_id":"t"}\n\n';
    const parsed = parseSseChunk(buffer);

    expect(parsed.events).toEqual([]);
  });
});
