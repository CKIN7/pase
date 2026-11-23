---
name: DevOps
description: CI con evaluación determinista, artefactos inmutables, contenedores, secretos, migraciones y observabilidad. Úsala al tocar workflows, Dockerfile, compose, deploy, variables de entorno o runbooks.
---

# DevOps

Resumen accionable. **Fuente de verdad:** `playbook/devops.md`.

## Cuándo usarla

- Editar `.github/workflows/*.yml`, `Dockerfile`, `.dockerignore` o compose.
- Cambiar tags, registro, deploy, healthchecks o rollback.
- Añadir secretos o variables de entorno.
- Diseñar migraciones que se aplican en producción.

## No negociable

- **Build once, deploy anywhere**; deploy por `sha-<full>` o `X.Y.Z`, nunca solo `latest`.
- **Lo que cuesta dinero no corre en cada PR**: la evaluación en CI usa fixtures
  grabadas (`EVAL_FIXTURES=replay`), sin claves ni tokens.
- Instalaciones deterministas: `uv sync --frozen`, `pnpm install --frozen-lockfile`.
- Servicios con healthcheck; nunca `sleep`.
- Secretos fuera de la imagen y del repo; `.env.example` completo en el mismo commit.
- Migraciones idempotentes y compatibles hacia atrás (expand/contract).
- Rollback probado antes de considerar el release listo.
- `/health` (liveness) y `/health/ready` (DB + Qdrant) fuera del rate limiter.
- Proveedor de LLM caído deja `degraded`, no `503`.
- Imagen con usuario no root; migraciones como job one-shot.

## Jobs de CI

| Job | Valida | Secretos |
|---|---|---|
| `lint` | ruff, mypy, fronteras de import | no |
| `test` | pytest con Qdrant como service | no |
| `web` | build SPA + widget, vitest | no |
| `eval` | `poe eval` con fixtures | no |
| `contract` | proveedores reales | sí (manual, en `main`) |
| `docker` | build de imagen | no |

## Deploy

```text
tag vX.Y.Z → imagen (sha-<full>, X.Y.Z) → migrate one-shot
           → up -d --remove-orphans → readiness → smoke /api/chat
```

## Rollback

1. Fijar `IMAGE_TAG` anterior.
2. `pull` + `up -d --remove-orphans`.
3. Verificar readiness y smoke.
4. Si la migración no es reversible: backup + documentar incidente.

## Referencias

| Necesito... | Documento |
|---|---|
| CI, contenedores, tags | `playbook/devops.md` |
| Migraciones expand/contract | `playbook/devops.md` → Migraciones |
| Checklist de release | `playbook/checklists/release.md` |

## Verificación

```bash
docker compose config
docker compose ps
curl http://localhost:8000/health
curl http://localhost:8000/health/ready
```
