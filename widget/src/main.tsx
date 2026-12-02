/** Punto de montaje del widget: API pública `PaseWidget.mount(...)`.

    <script src="https://cdn.restaurante/pase-widget.js"></script>
    <script>
      PaseWidget.mount({ apiUrl: "https://mi-restaurante.com/api/chat" });
    </script>

Todo vive en Shadow DOM: los estilos de la página anfitriona no entran, los
del widget no salen. Cero reglas de CSS ni colisiones de clases — requisito
para poder embeber en cualquier web sin conocer su CSS.
*/

import { h, render } from "preact";
import { useState } from "preact/hooks";

import { ChatPanel } from "./widget";
import styles from "./styles.css?inline";

export interface MountOptions {
  /** URL del endpoint de chat (default: /api/chat en el mismo origen). */
  apiUrl?: string;
  /** Lado de la pantalla del globo lanzador: "right" (default) o "left". */
  position?: "left" | "right";
  /** Arrancar con el panel abierto (default: cerrado). */
  startOpen?: boolean;
  /** Ancla de montaje; por defecto document.body. */
  target?: HTMLElement;
}

const HOST_ID = "pase-widget-host";

function Launcher(props: { apiUrl: string; side: "left" | "right"; startOpen: boolean }) {
  const [open, setOpen] = useState(props.startOpen);
  return (
    <>
      {open && <ChatPanel apiUrl={props.apiUrl} compact={true} side={props.side} />}
      <button
        class={`pase-launcher ${props.side}`}
        aria-label={open ? "Cerrar el chat" : "Abrir el chat"}
        onClick={() => setOpen(!open)}
      >
        {open ? "×" : "💬"}
      </button>
    </>
  );
}

export function mount(options: MountOptions = {}): HTMLElement {
  const existing = document.getElementById(HOST_ID);
  if (existing) existing.remove(); // re-montaje idempotente

  const host = document.createElement("div");
  host.id = HOST_ID;
  host.style.position = "relative";
  host.style.zIndex = "2147483647";
  (options.target ?? document.body).appendChild(host);

  const shadow = host.attachShadow({ mode: "open" });
  const style = document.createElement("style");
  style.textContent = styles;
  shadow.appendChild(style);

  const container = shadow.appendChild(document.createElement("div"));
  render(
    h(Launcher, {
      apiUrl: options.apiUrl ?? "/api/chat",
      side: options.position ?? "right",
      startOpen: options.startOpen ?? false,
    }),
    container,
  );
  return host;
}

// Consumo por <script>: window.PaseWidget.mount(...)
declare global {
  interface Window {
    PaseWidget: { mount: typeof mount };
  }
}
if (typeof window !== "undefined") {
  window.PaseWidget = { mount };
}
