# AGENTS.md

Punto de entrada para agentes y personas. **Este archivo es un índice, no una copia.**
La fuente de verdad es `playbook/`.

## Qué es este proyecto

**Pase** es un asistente conversacional para restaurante: responde preguntas sobre el
negocio con **citas verificables** y encamina la **reserva de mesa** a Calendly. Se
despliega en web propia y como widget embebible; email y WhatsApp son canales previstos,
no implementados.

Lo que hace vendible al proyecto no es el chat: es que cada respuesta es auditable y
cada cambio de modelo o de prompt se decide con métricas.

## Stack

| Capa | Tecnología |
|---|---|
| Backend | Python 3.12 + FastAPI + Pydantic v2 |
| LLM / embeddings | Google AI Studio (Gemini) tras puertos intercambiables |
| Vector store | Qdrant (Docker en local, gestionado en producción) |
| Persistencia | SQLite en local → PostgreSQL en producción (SQLAlchemy + Alembic) |
| Web | Vite + React 19 + TypeScript + Tailwind 4 |
| Widget | Vite + Preact + Shadow DOM |
| Compartido | `packages/contract` (tipos, parser SSE, render de citas) |

## Mapa del repositorio

```
backend/app/        api/ · core/ · providers/ · channels/
  core/             dominio y casos de uso; SIN SDKs ni HTTP
    ports/          Protocol de LLM, Embedding, Scheduling, VectorStore
    rag/            chunking, retrieval híbrido, umbrales
    routing/        clasificación de intención
    booking/        máquina de estados de reserva
    citations/      validador agnóstico del proveedor
    prompts/        prompts versionados (v1.md, v2.md...)
  providers/        implementaciones concretas + registry.py
  api/              routers FastAPI; solo traducen HTTP ↔ core
  channels/         web, embed, email, whatsapp
web/                SPA React
widget/             bundle embebible
packages/contract/  contrato compartido back ↔ front
corpus/             Markdown del restaurante (ES + EN)
eval/               dataset dorado, runner, baseline.json, fixtures
docs/decisions/     ADRs
playbook/           proceso y reglas (fuente de verdad)
spikes/             experimentos con fecha de caducidad; nunca se mergea
```

`engineering-playbook-kit/` es el kit original sin adaptar. Se conserva como
referencia; **no editarlo**: lo que manda es `playbook/`.

## Comandos

Runner único: `uv run poe <tarea>` (no hay `make` en este equipo).

| Comando | Qué hace |
|---|---|
| `uv sync` | instala/actualiza dependencias |
| `uv run poe dev` | Qdrant (docker) + API + Vite en paralelo |
| `uv run poe api` | solo API con recarga |
| `uv run poe web` | solo front |
| `uv run poe lint` | ruff + mypy + fronteras de import |
| `uv run poe test` | unitarias e integración |
| `uv run poe test:contract` | contrato contra cada proveedor (requiere key) |
| `uv run poe eval` | evaluación con dataset dorado y comparación con baseline |
| `uv run poe eval:record` | regraba fixtures (cuesta tokens) |
| `uv run poe ingest` | reindexa `corpus/` |
| `pnpm -C web build` | build de la SPA |
| `pnpm -C widget build` | build del widget |

Antes de cualquier push: `uv run poe lint && uv run poe test && uv run poe eval`.

## Reglas duras

1. **`core/` no importa SDKs ni HTTP ni ORM.** Prohibido `google`, `openai`,
   `qdrant_client`, `httpx`, `fastapi`, `sqlalchemy`. Lo verifica
   `tests/architecture/test_import_boundaries.py`.
2. **Un solo composition root:** `backend/app/bootstrap.py::create_app`. Las
   dependencias se inyectan; no hay singletons globales.
3. **Todo cruza por `Protocol`.** Cambiar de proveedor es cambiar `.env`, nunca código.
4. **El LLM propone; el código valida.** Disponibilidad, citas y alérgenos no se
   aceptan sin comprobación determinista.
5. **Prompt nuevo = archivo nuevo.** No se edita un prompt en producción sin versión
   y sin evaluación.
6. **Ningún cambio de prompt, modelo o parámetro de recuperación se mergea sin
   `poe eval`** y sin regresión frente a `eval/baseline.json`.
7. **`false_availability` y `citation_validity` son puertas, no métricas.** 0
   disponibilidades inventadas y 100% de citas válidas.
8. Secretos solo en `.env`; `.env.example` documenta cada variable nueva.
9. `main` protegida: PR, checks verdes, sin force-push.

## Cuándo leer cada documento

| Situación | Documento |
|---|---|
| Saber qué toca ahora, en qué orden y en cuántos PRs | `playbook/phases.md` |
| Añadir capa, endpoint, caso de uso o test | `playbook/architecture.md` |
| Tocar prompts, retrieval, chunking, citas o evaluación | `playbook/rag.md` |
| Crear ramas, commitear, abrir PR, cortar release | `playbook/contributing.md` |
| Tocar CI, Docker, deploy, secretos o migraciones | `playbook/devops.md` |
| Antes de mergear | `playbook/checklists/pull-request.md` |
| Antes de release | `playbook/checklists/release.md` |
| Registrar una decisión | `docs/decisions/` con `playbook/_template-adr.md` |

## Trampas conocidas de este proyecto

- **Calendly Free no tiene API.** El bot nunca afirma disponibilidad: entrega enlace
  con parámetros precargados. Ver `docs/decisions/0003`.
- **Cambiar el modelo de embeddings invalida el índice.** Nombre de colección incluye
  modelo y dimensión; reindexar es obligatorio, no opcional.
- **Gemini difiere de OpenAI en salida estructurada.** El adaptador declara
  `capabilities` y repara JSON inválido; no asumir soporte.
- **El corpus es de negocio, no de ingeniería.** Alérgenos e idiomas son datos
  sensibles: solo literal del documento, nunca inferencia.
