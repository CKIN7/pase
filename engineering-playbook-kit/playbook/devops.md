# DevOps

> **Tipo:** Guía · **Alcance:** CI, CD, contenedores, secretos, migraciones y operación · **Revisión:** 2026-11-15

Prácticas para construir, publicar y desplegar un servicio sin depender del entorno
del desarrollador. El objetivo es un artefacto inmutable por release, un deploy
repetible y un rollback probado.

## Contexto del proyecto

> **Adaptar al copiar el kit.**
>
> - CI: `.github/workflows/ci.yml` — jobs `build`, `test`, `migrations`, `docker`.
> - CD: `.github/workflows/release.yml` — build/push a GHCR y deploy en un runner
>   self-hosted.
> - Imagen: `source/Dockerfile` multi-stage; un solo artefacto sirve API y workers.
> - Registro: `ghcr.io/<owner>/<repo>` con tags por SHA y por release.
> - Orquestación: Docker Compose (`docker-compose.yml`, `docker-compose.prod.yml`).

---

## Principios

1. **Build once, deploy anywhere:** la misma imagen se valida, publica y despliega.
2. **Tags inmutables:** cada deploy referencia un SHA o una versión, nunca `latest`
   como único identificador.
3. **Configuración por entorno:** todo lo que cambia entre entornos va por variables
   de entorno; nada de secretos en la imagen ni en el repo.
4. **Migraciones compatibles hacia atrás:** la versión anterior debe seguir funcionando
   durante y después del rollout.
5. **Rollback primero:** si no se puede volver atrás en minutos, el deploy no está
   listo.
6. **Mínimo privilegio:** tokens acotados, permisos de workflow explícitos y usuario no
   root en los contenedores.

## CI

Un pipeline mínimo tiene cuatro jobs y todos son obligatorios para `main`:

| Job | Qué valida | Si falla... |
|-----|------------|-------------|
| `build` | instalación limpia + compilación | el código no compila |
| `test` | suite completa con servicios reales | hay regresión funcional |
| `migrations` | migraciones desde cero y segunda pasada idempotente | el esquema no es reproducible |
| `docker` | build de la imagen (sin push en PR) | el artefacto no se puede construir |

Reglas:

- Usar `npm ci` (o el equivalente determinista), nunca `npm install` en CI.
- Fijar versiones de runtime y de servicios (`node-version`, `mysql:8.0`,
  `redis:7-alpine`).
- Levantar dependencias como *services* con healthchecks; no dormir con `sleep`.
- Cachear dependencias y capas de build (`cache: npm`, `cache-from/to: type=gha`).
- `permissions:` explícitos y al mínimo (`contents: read`, `packages: write` solo donde
  haga falta).
- `concurrency` para cancelar runs viejos en CI, pero no en release:
  `cancel-in-progress: false` en deploy.
- Timeouts en todos los jobs para no quemar minutos.
- Separar CI de release: CI valida ramas; release publica y despliega.

### Protección de `main`

- PR obligatorio.
- Checks `build`, `test` y `migrations` obligatorios.
- Merge commits habilitados; squash y rebase deshabilitados.
- No permitir push directo ni force-push.
- Si el proyecto tiene CD, exigir environment con aprobación para producción.

## Contenedores

- Imagen **multi-stage**: un stage compila, otro instala solo dependencias de
  producción y copia el artefacto.
- Correr como usuario no root (`USER node` o equivalente).
- `.dockerignore` con `node_modules`, `.git`, tests, logs y `.env`.
- Copiar solo lo necesario: artefacto compilado, assets estáticos y migraciones.
- `CMD`/`ENTRYPOINT` explícito; un proceso por contenedor.
- Healthcheck en la imagen o en el compose, apuntando a endpoints livianos.
- No instalar herramientas de debug en la imagen de producción.
- Un solo artefacto puede servir varios procesos (API, workers): el comando cambia,
  la imagen no.

### Tags

| Evento | Tags |
|--------|------|
| PR | build, sin push |
| push a `develop` | `sha-<short>`, `develop` |
| push a `main` | `sha-<full>`, `latest` |
| tag `vX.Y.Z` | `sha-<full>`, `X.Y.Z` |

`latest` es una comodidad, no una referencia de deploy. El deploy usa `sha-<full>` o
`X.Y.Z`.

## CD

Flujo por defecto:

```text
push a main / tag vX.Y.Z
  → job docker: build + push :sha-<full> (+ latest / X.Y.Z)
  → job deploy (environment production)
      login al registro
      pull de la imagen
      migraciones one-shot
      up -d --remove-orphans
      readiness check (GET /health/ready) con timeout
```

Reglas:

- El deploy corre después de publicar la imagen, nunca en paralelo.
- Fijar `IMAGE_TAG=sha-<full>` por rollout.
- Aplicar migraciones antes de arrancar la nueva versión, como job one-shot.
- Esperar readiness real (MySQL + Redis), no solo que el contenedor exista.
- Fallar el job si cualquier paso devuelve código distinto de cero.
- Un environment `production` con aprobación manual y secretos propios.
- Si el deploy es self-hosted, documentar etiquetas del runner y requisitos
  (`docker`, `docker compose`, ruta de despliegue).

### Rollback

1. Volver al `IMAGE_TAG` anterior.
2. `pull` y `up -d --remove-orphans`.
3. Verificar readiness.
4. Si la migración no es reversible, restaurar backup y documentar el incidente.

El rollback debe probarse al menos una vez por release candidate.

## Secretos

- `.env` nunca se commitea; el repo incluye un `.env.example` sin valores reales.
- En CI/CD, usar secretos del repositorio o del environment, no variables en texto.
- Preferir OIDC o tokens de corta duración sobre PAT permanentes.
- Tokens de registro con el mínimo scope (`read:packages` para pull).
- Rotar credenciales cuando alguien deja el equipo o se sospecha filtración.
- No imprimir secretos en logs; enmascarar `Authorization`, cookies y cuerpos
  sensibles.
- Separar secretos por entorno (staging ≠ producción).

## Migraciones

- Versionadas en el repo y aplicadas por una herramienta, no a mano.
- Idempotentes: correrlas dos veces no rompe nada.
- **Expand/contract** para cambios incompatibles:
  1. Agregar columnas/tablas nuevas sin romper la versión actual.
  2. Desplegar código que escribe en ambos formatos o tolera nulos.
  3. Migrar datos en un job separado.
  4. Eliminar lo viejo en un release posterior.
- Nunca hacer `DROP`/`RENAME` en el mismo release que el cambio de código que los usa.
- Probar en CI desde una base vacía y sobre una base con datos representativos.
- En un rollback, la versión anterior debe poder leer el esquema nuevo.

## Observabilidad

- **Liveness:** `GET /health` responde 200 si el proceso está vivo.
- **Readiness:** `GET /health/ready` verifica dependencias críticas y devuelve 503 con
  detalle de qué falló.
- Montar healthchecks **antes** del rate limiter y de la autenticación.
- Logs estructurados (JSON) con nivel, timestamp, request id y contexto; sin datos
  personales.
- Métricas mínimas: latencia, tasa de error, saturación de pool, profundidad de colas,
  reintentos y fallos de jobs.
- Alertas sobre síntomas del usuario (errores 5xx, readiness caído, cola atascada), no
  sobre cada métrica.
- Retención de logs definida; los logs dentro del contenedor son efímeros.

## Operación

- **Backups:** programar dump de la base y snapshot de volúmenes fuera del host.
  Probar la restauración, no solo el backup.
- **Reverse proxy/TLS:** si se expone fuera de localhost, poner Caddy/Nginx delante y
  activar `TRUST_PROXY` para que el rate limiter use la IP real.
- **Pool de conexiones:** el límite por réplica se multiplica por la cantidad de
  réplicas. Ajustar al límite del servidor.
- **Singletons:** los schedulers y workers con cron deben correr en una sola réplica.
- **Paneles internos:** Bull Board, métricas y admin no se exponen públicamente sin
  autenticación.
- **Dependencias con estado:** Redis standalone es un punto único de falla; documentar
  la migración a una opción gestionada cuando el uso crezca.

## Checklist de release

- [ ] CI verde en `develop` y en el PR a `main`.
- [ ] Imagen publicada con tag inmutable.
- [ ] Migraciones probadas desde cero y sobre datos existentes.
- [ ] Rollback definido y probado.
- [ ] Secretos y variables del environment revisados.
- [ ] Readiness check pasa después del deploy.
- [ ] Backups recientes.
- [ ] Tag `vX.Y.Z` creado y `develop` sincronizado.

## Adaptación a otro proyecto

- Reemplazar GHCR por el registro real (ECR, GCR, Docker Hub) y ajustar permisos.
- Cambiar el runner self-hosted por el destino real (Kubernetes, ECS, VM, PaaS).
- Si no hay Docker, conservar los principios: artefacto inmutable, config por entorno,
  migraciones compatibles y rollback.
- Ajustar los servicios de CI al motor de base de datos y cache del proyecto.
- Si el proyecto es serverless, reemplazar readiness por smoke tests post-deploy y
  versionado de funciones.
