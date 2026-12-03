# Runbook de despliegue (fase 6 PR 6)

Garantía del PR: **una máquina nueva → 1 hora → `https://<dominio>`
sirviendo Pase en producción**, sin pasos que existan solo en mi cabeza.

## 0. Requisitos

| Necesitas | Detalle |
|---|---|
| VPS | Ubuntu 24.04, 2 vCPU / 4 GB ascienden con solera |
| Docker + compose | `curl -fsSL https://get.docker.com \| sh` |
| Dominio | registro A → IP del VPS; propagado |
| Cuenta Gemini | `GEMINI_API_KEY` (AI Studio) |
| Cuenta KalendMe (opcional) | credenciales vía `scripts/kalendme_ids.py` o dashboard |

## 1. Puesta en marcha (copy-paste)

```bash
git clone <repo-url> pase && cd pase
cp .env.example .env
$EDITOR .env   # ver la tabla de abajo — sin valores por defecto ingenuos
docker compose -f compose.prod.yml up -d --build
```

El stack completa solo: **Postgres healthy → `migrate` (alembic upgrade
head) → api**, y Caddy obtiene el certificado de Let's Encrypt si
`PASE_DOMAIN` resuelve a esta máquina.

### Variables del `.env` que NO tienen default seguro

| Variable | Por qué |
|---|---|
| `POSTGRES_PASSWORD` | sin ella, el compose falla en el arranque (a propósito) |
| `GEMINI_API_KEY` | prod lo exige; si falta, la api muere, no degrada |
| `KALENDME_API_KEY` (+ USER/LINK_ID en `TENANTS_JSON`) | reservas reales |
| `ADMIN_TOKEN` | si va vacío, el panel admin queda deshabilitado (fail closed) |
| `PASE_DOMAIN` | HTTPS |

Opcionales ajustables: `RATE_LIMIT_PER_MINUTE` (60), `TRACE_RETENTION_DAYS`
(30), `DEFAULT_TENANT`, `TENANTS_JSON` (corpus y calendario por tenant).

## 2. Corpus inicial de cada restaurante

```bash
# en el host (usa tu .venv local apuntando al DATABASE_URL del VPS):
uv run poe ingest --tenant <id>
uv run poe eval            # puertas en verde antes de darlo por listo
```

## 3. Verificación del despliegue (smoke test)

```bash
curl -fsS https://<dominio>/health | jq .status              # "ok"
curl -fsS https://<dominio>/widget/pase-widget.js -o /dev/null -w '%{http_code}\n'  # 200
curl -fsS https://<dominio>/api/chat -X POST -H 'Content-Type: application/json' \
     -d '{"text":"hola","locale":"es"}' | head -c 200        # streaming SSE
```

Y las puertas admin: `https://<dominio>/api/admin/corpus/demo/view`
(en default_cloud: sin `X-Admin-Token` correcto responde 403; el panel
se abre en el navegador de quien audiencia con el token en un header).

El widget queda embebible en cualquier web con las dos líneas de
`docs/widget-embed.md` (las que entregan `X-Tenant` vía proxy).

## 4. Operación

| Tarea | Comando |
|---|---|
| Logs | `docker compose -f compose.prod.yml logs -f api` |
| Trazas (post deploy) | panel `https://<dominio>/api/traces/view` — turnos, citas y errores por tenant |
| Métrica de uso/costo | `GET /api/admin/metrics?days=30` con token (traces); coste en euros: consume el dashboard del portal del LLM (referencia en el ADR del coste) |
| Respaldo manual | `docker compose -f compose.prod.yml exec backup ls /backups` |
| Restaurar una copia | `docker compose ... stop api; docker run --rm -v pase-backups:/backups -i postgres:16-alpine pg_restore -h db -U pase -d pase --clean < <fichero>.dump` (bajo demanda, con la api parada) |
| Purga de trazas RGPD | automática al arrancar (y repetible llamando al sink) |

Backup automático el cron interno del contenedor `backup`: pg_dump
diario a /backups (volumen `pase-backups`), borrado de >14 días.
La primera restauración de la vida del proyecto debe probarse en un
entorno limpio: backup sin prueba no es backup.

## 5. Update y rollback

```bash
# update: git pull, build, migra, arranca
git fetch --tags && git checkout <tag>
docker compose -f compose.prod.yml up -d --build

# rollback: el tag anterior, sin tocar Postgres (migraciones idempotentes hacia delante)
git checkout <tag-anterior>
docker compose -f compose.prod.yml up -d --build
# (un downgrade de esquema solo con restauración: pg_restore, no Alembic down)
```

## 6. Checklist go-live (marcar en vivo)

```
[ ] .env con secretos y permisos 600            (chmod 600 .env)
[ ] docker compose up -d --build ⇒ exit 0, health ok
[ ] https · Caddy publicó el certificado LE
[ ] /health ok · /api/chat streaming con citas reales
[ ] /widget/pase-widget.js servido · panel de trazas lleno
[ ] admin responde 403 sin token y 200 con él
[ ] backup diario creado y probado una restauración
[ ] calendario del restaurante conectado (reserva de prueba real)
```

Con la checklist completa, la fase 6 redondea `v1.0.0` — el tag que
que firma el contrato del producto.
