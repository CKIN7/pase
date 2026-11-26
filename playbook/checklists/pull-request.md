# Checklist de pull request

> Usar antes de abrir o mergear. Si algo no aplica, tacharlo con la razón.

## Alcance

- [ ] Un solo tema; refactor y feature van separados.
- [ ] La rama nace de `main` (`hotfix/*` desde el tag en producción).
- [ ] El nombre describe el cambio.
- [ ] El diff no incluye generados, logs, `data/`, `.env` ni datos reales.
- [ ] Menos de ~400 líneas de diff, o hay justificación.

## Commits

- [ ] Conventional Commits, resumen ≤72 caracteres en imperativo.
- [ ] Un commit por cambio lógico; el repo compila en cada uno.
- [ ] El cuerpo explica el porqué, no el diff.
- [ ] Sin `WIP` ni fixups.

## Validación

- [ ] `uv run poe lint` en verde (ruff + mypy + fronteras de import).
- [ ] `uv run poe test` en verde.
- [ ] `pnpm -C web build` y `pnpm -C web test` si se tocó front.
- [ ] `pnpm -C widget build` si se tocó el widget.
- [ ] Flujo manual probado y descrito en el PR.
- [ ] La integración usa Qdrant de test, no la base de desarrollo.

## RAG y calidad (obligatorio si aplica)

- [ ] ¿Toca `corpus/`, `core/prompts/`, `core/rag/params.py`, modelo o embeddings?
- [ ] `uv run poe eval` ejecutado y tabla antes/después en el PR.
- [ ] `recall@5` no cae más de 2 puntos frente a `eval/baseline.json`.
- [ ] `citation_validity == 1.00`.
- [ ] `false_availability == 0`.
- [ ] Prompt nuevo en archivo nuevo con versión, no edición en caliente.
- [ ] Si corrige un fallo real, se añadió el caso al dataset.
- [ ] `baseline.json` actualizado solo si la mejora es deliberada.

## Arquitectura

- [ ] La dependencia va hacia adentro (`api → core → ports → providers`).
- [ ] `core/` no importa SDKs, `httpx`, `fastapi` ni ORM.
- [ ] Las instancias nuevas se crean en `bootstrap.py`.
- [ ] La entrada está validada con su schema de Pydantic.
- [ ] Los errores usan `AppError` y el handler central.
- [ ] `tenant_id` se resuelve en el servidor, nunca desde el cliente.
- [ ] Ninguna garantía del producto depende del criterio del LLM.

## Datos y operación

- [ ] Migración compatible hacia atrás e idempotente.
- [ ] La ingesta es idempotente por `document.hash`.
- [ ] Si cambió el modelo de embeddings: colección nueva y reindexado, no reutilizada.
- [ ] Config nueva validada al arrancar y documentada en `.env.example`.
- [ ] Endpoints internos (trazas, admin) protegidos.

## Documentación

- [ ] README o playbook actualizado si cambió el flujo.
- [ ] ADR en `docs/decisions/` si cambió una decisión de arquitectura.
- [ ] El índice (`AGENTS.md`) refleja la realidad.

## Merge

- [ ] CI verde.
- [ ] Merge `--no-ff` para rama de fase (conserva historial) o squash para cambio
      suelto.
- [ ] Rama borrada tras el merge.
