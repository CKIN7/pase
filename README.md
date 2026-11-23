# Pase

Asistente conversacional para restaurantes: responde citando la fuente exacta y
encamina la reserva a Calendly. La calidad se mide: ningún cambio de prompt, modelo o
recuperación se acepta sin pasar la evaluación.

> **Pase** — lo que no está en la carta, no sale.

- **Documentación de proceso:** [`playbook/`](./playbook/README.md)
- **Decisiones de arquitectura:** [`docs/decisions/`](./docs/decisions)
- **Instrucciones para agentes:** [`AGENTS.md`](./AGENTS.md)

## Estado

**Fase 0 completada** (`v0.1.0`): esqueleto, contrato de eventos, SSE, fronteras de
import verificadas y SPA funcionando en modo eco. Fase 1 (corpus e ingesta) pendiente
de autorización.

Lo que ya está decidido y registrado:

| Decisión | ADR |
|---|---|
| Nombre y posicionamiento | [0007](./docs/decisions/0007-nombre-pase.md) |
| Stack Python/FastAPI + Vite/React | [0001](./docs/decisions/0001-stack.md) |
| Proveedores intercambiables por puertos | [0002](./docs/decisions/0002-puertos-y-adaptadores.md) |
| Reservas por enlace de Calendly (sin API) | [0003](./docs/decisions/0003-calendly-link-only.md) |
| Canales como adaptadores finos | [0004](./docs/decisions/0004-canales-adaptadores.md) |
| Evaluación como puerta de calidad | [0005](./docs/decisions/0005-evaluacion-como-puerta.md) |
| Multi-tenant desde el inicio | [0006](./docs/decisions/0006-multitenant.md) |

## Requisitos

- Python 3.12 y [uv](https://docs.astral.sh/uv/)
- Node 24 y pnpm 12
- Docker (solo para Qdrant)

## Arranque rápido

```bash
cp .env.example .env        # ANSWER_PROVIDER=echo no necesita claves
uv sync
uv run poe dev              # Qdrant + API (:8000) + web (:5173)
```

Por separado: `uv run poe api`, `uv run poe web`, `docker compose up -d qdrant`.

## Verificación

```bash
uv run poe lint             # ruff + formato + mypy
uv run poe test             # 24 tests: contrato, chat, salud, fronteras, config
pnpm -C web test            # parser SSE
pnpm -C web build
```

## Principio

> El LLM propone, el código valida, el proveedor externo decide.

Ninguna respuesta sin cita verificable. Ninguna disponibilidad afirmada sin enlace de
Calendly. Ningún cambio de modelo sin tabla comparativa.
