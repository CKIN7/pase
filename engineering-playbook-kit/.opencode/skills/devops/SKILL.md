---
name: DevOps
description: CI/CD, contenedores, secretos, migraciones, deploy, rollback y observabilidad. Úsala al tocar workflows de GitHub Actions, Dockerfile, compose, pipelines, deploy, variables de entorno o runbooks de operación.
---

# DevOps

Resumen accionable de entrega y operación. **Fuente de verdad:** `playbook/devops.md`
(desde la raíz del repo). Abrir solo la sección necesaria.

## Cuándo usarla

- Editar `.github/workflows/*.yml`, `Dockerfile`, `.dockerignore` o compose.
- Cambiar tags, registro, deploy, healthchecks o rollback.
- Agregar o rotar secretos y variables de entorno.
- Diseñar migraciones que se aplican en producción.

## Reglas no negociables

- **Build once, deploy anywhere:** la misma imagen se valida, publica y despliega.
- Tags inmutables: el deploy usa `sha-<full>` o `X.Y.Z`, nunca solo `latest`.
- Configuración por entorno; secretos fuera de la imagen y del repo.
- Migraciones idempotentes y compatibles hacia atrás (expand/contract).
- Rollback probado antes de considerar el release listo.
- Healthchecks `GET /health` (liveness) y `GET /health/ready` (dependencias) fuera del
  rate limiter.
- Permisos de workflow explícitos y al mínimo; usuario no root en contenedores.

## Pipeline mínimo

| Job | Valida |
|-----|--------|
| `build` | `npm ci` + compilación |
| `test` | suite con MySQL/Redis como services |
| `migrations` | desde cero y segunda pasada idempotente |
| `docker` | build de imagen (push solo en `develop`/`main`) |

- `concurrency` cancela runs viejos en CI; en release `cancel-in-progress: false`.
- No usar `sleep`: healthchecks de services.
- Cachear dependencias y capas (`cache: npm`, `type=gha`).

## Tags de imagen

| Evento | Tags |
|--------|------|
| PR | build sin push |
| `develop` | `sha-<short>`, `develop` |
| `main` | `sha-<full>`, `latest` |
| `vX.Y.Z` | `sha-<full>`, `X.Y.Z` |

## Deploy

```text
publicar imagen → pull por tag inmutable → migraciones one-shot
→ up -d --remove-orphans → readiness check con timeout
```

- Fallar si cualquier paso devuelve código distinto de cero.
- Environment `production` con aprobación y secretos propios.
- Un scheduler/cron en una sola réplica.

## Rollback

1. Fijar el `IMAGE_TAG` anterior.
2. `pull` + `up -d --remove-orphans`.
3. Verificar readiness.
4. Si la migración no es reversible: restaurar backup y documentar el incidente.

## Migraciones

- Versionadas, idempotentes, probadas desde cero y sobre datos existentes.
- Nunca `DROP`/`RENAME` en el mismo release que el código que los usa.
- La versión anterior debe poder leer el esquema nuevo.

## Referencias (leer bajo demanda)

| Necesito... | Sección |
|-------------|---------|
| Jobs y reglas de CI | `playbook/devops.md` → CI |
| Imagen y tags | → Contenedores |
| Flujo de deploy y rollback | → CD |
| Secretos | → Secretos |
| Expand/contract | → Migraciones |
| Healthchecks y métricas | → Observabilidad |
| Checklist de release | `playbook/checklists/release.md` |

## Verificación

```powershell
docker compose config
docker compose ps
curl http://localhost:8089/health
curl http://localhost:8089/health/ready
```
