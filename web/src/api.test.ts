import { describe, expect, it } from "vitest";

import { parseSseChunk } from "./api";

describe("parseSseChunk", () => {
  it("extrae un evento completo", () => {
    const { events, rest } = parseSseChunk('event: token\ndata: {"type":"token","text":"hola "}\n\n');

    expect(rest).toBe("");
    expect(events).toEqual([{ type: "token", text: "hola " }]);
  });

  it("conserva el bloque incompleto en rest", () => {
    const { events, rest } = parseSseChunk('event: token\ndata: {"type":"token","text":"hol');

    expect(events).toEqual([]);
    expect(rest).toContain("hol");
  });

  it("reconstruye un evento partido en dos lecturas", () => {
    const first = parseSseChunk('event: token\ndata: {"type":"token","text":"ho');
    const second = parseSseChunk(first.rest + 'la "}\n\n');

    expect(first.events).toEqual([]);
    expect(second.events).toEqual([{ type: "token", text: "hola " }]);
  });

  it("ignora bloques con JSON corrupto sin romper el resto", () => {
    const raw =
      'event: token\ndata: {roto}\n\n' +
      'event: done\ndata: {"type":"done","message_id":"m","trace_id":"t","session_id":"s"}\n\n';

    const { events } = parseSseChunk(raw);

    expect(events).toHaveLength(1);
    expect(events[0]?.type).toBe("done");
  });

  it("descarta eventos cuyo nombre no coincide con el payload", () => {
    const { events } = parseSseChunk('event: done\ndata: {"type":"token","text":"x"}\n\n');

    expect(events).toEqual([]);
  });

  it("acepta finales de línea CRLF", () => {
    const { events } = parseSseChunk(
      'event: token\r\ndata: {"type":"token","text":"ok"}\r\n\r\n',
    );

    expect(events).toEqual([{ type: "token", text: "ok" }]);
  });
});
