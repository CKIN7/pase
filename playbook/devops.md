# DevOps

> **Alcance:** CI, artefactos, contenedores, secretos, migraciones y operación · **Revisión:** 2026-11-23

Reglas para construir, validar y desplegar sin depender del entorno de quien programa.
Objetivo: un artefacto inmutable por release, un rollback probado y **evaluación en CI
sin coste**.

## Trampas conocidas

- **Qdrant sobre bind mount de Windows se corrompe en apagones.** El mmap de
  Qdrant leyendo un volumen montado desde NTFS (Docker Desktop) puede servir
  páginas a cero tras un apagado sucio del demonio: los puntos conservan su
  payload pero el vector vale `0.0` — la rama densa muere sin error (coseno 0
  con todo) y el BM25 lo tapa. Ocurrió tres veces en desarrollo. Reglas: el
  volumen de Qdrant local es **named volume** (ext4 dentro de la VM), nunca
  `./data/qdrant:/qdrant/storage`. El síntoma se diagnostica con
  `best_dense_score = 0.0` en `/api/search` con BM25 funcionando, y se repara
  con `poe ingest --force` (los vectores reales viven en la caché SQLite).
  El eval lo detecta solo: recall@5 colapsa con la puerta en rojo.

## Contexto del proyecto

- CI: `.github/workflows/ci.yml` — jobs `lint`, `test`, `web`, `eval`.
- CD: `.github/workflows/release.yml` — imagen a GHCR + deploy por Compose.
- Imagen: `Dockerfile` multi-stage; sirve API y estáticos (SPA y widget) en un proceso.
- Registro: `ghcr.io/<owner>/<repo>` con tags `sha-<full>` y `X.Y.Z`.
- Entornos: local (SQLite + Qdrant Docker) · producción (PostgreSQL + Qdrant gestionado).

---

## Principios

1. **Build once, deploy anywhere.**
2. **Tags inmutables:** el deploy referencia `sha-<full>` o `X.Y.Z`, nunca `latest`.
3. **Config por entorno, secretos fuera de la imagen.**
4. **Migraciones compatibles hacia atrás** (expand/contract).
5. **Rollback primero:** si no se vuelve atrás en minutos, no está listo.
6. **Lo que cuesta dinero no corre en cada PR.**

## CI

| Job | Valida | Necesita secretos |
|---|---|---|
| `lint` | ruff, mypy, fronteras de import (core sin SDKs) | no |
| `test` | pytest unitarias + integración con Qdrant como service | no |
| `web` | `pnpm install --frozen-lockfile`, build de SPA y widget, vitest | no |
| `eval` | `poe eval` con **fixtures grabadas** | no |
| `contract` | suite de contrato por proveedor | sí (solo en `main`, manual) |
| `docker` | build de imagen (push solo en tag) | no |

Reglas:

- Deterministas: `uv sync --frozen`, `pnpm install --frozen-lockfile`. Nunca `install` suelto.
- Versiones fijadas: `python-version: 3.12`, `qdrant/qdrant:v1.x` exacta.
- Servicios con healthcheck; **nunca `sleep`**.
- Caché de `uv` y de `pnpm`; capas Docker con `cache-from/to: type=gha`.
- `permissions:` mínimos; `concurrency` con `cancel-in-progress: true` en PR.
- Timeouts en todos los jobs.
- `docker` **no** se construye en cada PR hasta que exista deploy real: es lento y no
  informa. Se activa con el primer despliegue.

### Evaluación en CI sin gastar tokens

`eval/fixtures/` contiene respuestas de LLM y vectores grabados, indexados por hash de
entrada. `poe eval` en CI usa `EVAL_FIXTURES=replay`:

- Si un caso no tiene fixture (prompt nuevo o corpus cambiado), el job **falla con la
  lista de fixtures que faltan**. Eso obliga a regrabar a propósito y a revisar el
  cambio de métricas.
- Regrabar (`poe eval:record`) es un acto deliberado, con coste y con PR propio.

Esto es lo que permite tener una puerta de calidad real sin factura por PR.

### Protección de `main`

- PR obligatorio, checks `lint`, `test`, `web` y `eval` obligatorios.
- Push directo y force-push deshabilitados.
- Squash habilitado; merge commit permitido para releases.

## Contenedores

- Multi-stage: `builder` (deps con `uv`) → `runtime` (sin compiladores, sin tests).
- `USER` no root; `PYTHONUNBUFFERED=1`.
- `.dockerignore`: `.git`, `.venv`, `node_modules`, `web/dist`, `eval/fixtures` pesadas,
  `data/`, `.env`.
- La imagen incluye `web/dist` y `widget/dist` copiados del stage de build; un solo
  proceso sirve API y estáticos.
- `HEALTHCHECK` en la imagen apuntando a `/health`.
- Sin herramientas de debug en producción.
- Migraciones como **job one-shot**, no al arrancar la app.

### Tags

| Evento | Tags |
|---|---|
| PR | build sin push |
| push a `main` | `sha-<short>` |
| tag `vX.Y.Z` | `sha-<full>`, `X.Y.Z`, `latest` |

`latest` es comodidad, no referencia de deploy.

## CD

```text
tag vX.Y.Z → build + push imagen → job migrate (one-shot)
           → up -d --remove-orphans → readiness con timeout → smoke test
```

- `IMAGE_TAG=sha-<full>` fijado por rollout.
- Readiness real: DB, Qdrant y estado del proveedor de LLM.
- El proveedor de LLM **no** tumba el readiness: si Gemini responde 429 se marca
  `degraded`, no `503`. El chat debe seguir contestando lo que pueda.
- Cualquier paso con código ≠ 0 falla el job.
- Environment `production` con aprobación y secretos propios.

### Rollback

1. Fijar `IMAGE_TAG` anterior.
2. `pull` + `up -d --remove-orphans`.
3. Verificar readiness y un smoke de `/api/chat`.
4. Si la migración no es reversible: restaurar backup y documentar el incidente.

Se ensaya al menos una vez por release candidate.

## Secretos

- `.env` nunca se commitea; `.env.example` lista **todas** las variables.
- En CI/CD: secretos del repositorio o del environment, nunca en texto.
- Claves por entorno: `GEMINI_API_KEY` de desarrollo ≠ de producción.
- Rotar si alguien deja el proyecto o hay sospecha de filtración.
- Enmascarar `Authorization`, claves y cuerpos con PII en logs.
- **Presupuesto y alerta de gasto** configurados en el proveedor de LLM; es parte de la
  operación, no un extra.

## Migraciones

- Alembic versionado; nunca cambios a mano.
- Idempotentes: correrlas dos veces no rompe nada.
- **Expand/contract**:
  1. añadir columnas/tablas sin romper la versión actual;
  2. desplegar código que tolera ambos formatos;
  3. migrar datos en job aparte;
  4. eliminar lo viejo en un release posterior.
- Local con SQLite y producción con PostgreSQL: **evitar SQL específico de motor**;
  si un cambio necesita `ALTER` exótico, se prueba contra PostgreSQL en CI.
- En rollback, la versión anterior debe poder leer el esquema nuevo.

## Observabilidad

- `GET /health` — liveness, sin dependencias.
- `GET /health/ready` — DB + Qdrant; `degraded` si falla el proveedor de LLM.
- Healthchecks **antes** de rate limiter y autenticación.
- Logs JSON con `trace_id`, `tenant_id`, `session_id`; sin PII.
- Cada turno guarda traza: intención, candidatos con score, chunks elegidos,
  `prompt_hash`, tokens, latencia, validación de citas.
- Métricas mínimas: latencia p50/p95, tasa de error, tokens por turno, coste estimado,
  tasa de `insufficient_context`, tasa de handoff.
- Alertas sobre síntomas: 5xx, readiness caído, coste diario fuera de rango, tasa de
  `false_availability` > 0 (esto es incidente, no métrica).

## Operación

- Backups de PostgreSQL y snapshot del volumen de Qdrant; **probar la restauración**.
- Reverse proxy con TLS (Caddy/Nginx) delante; `TRUST_PROXY` para rate limit por IP real.
- Pool de conexiones ajustado por réplica, no por servidor.
- Reindexado del corpus es una operación con runbook: crear colección nueva → ingesta →
  verificar conteo → cambiar alias → borrar la vieja.
- El panel de trazas y el admin de ingesta **no** se exponen sin autenticación.
- Cron de reingesta corre en una sola réplica.

## Checklist de release

- [ ] CI verde en `main`.
- [ ] `poe eval` sin regresión y tabla en el PR.
- [ ] Imagen publicada con tag inmutable.
- [ ] Migraciones probadas desde cero y sobre datos existentes.
- [ ] Rollback definido y probado.
- [ ] `.env.example` y secretos del environment revisados.
- [ ] Readiness y smoke de `/api/chat` tras el deploy.
- [ ] Backups recientes.
- [ ] Tag `vX.Y.Z` y changelog.
