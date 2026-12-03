# Runbook: corpus y reindexado (fase 6 PR 4)

El corpus es el contenido vivo del negocio: cuando cambia la carta,
los horarios o los alérgenos, hay que reindexar. Este documento es
el paso a paso para hacerlo **sin romper la evaluación**.

## Reglas duras del corpus

1. **Solo literal del documento, nunca inferencia** — alérgenos, idiomas
   y precios son datos sensibles del negocio. Si el corpus no lo dice,
   el bot no lo inventa (el validador lo garantiza).
2. Frontmatter obligatorio en cada `.md`:

   ```
   ---
   seccion: horarios      # qué cambia si editas: ninguna máquina lo deduce
   idioma: es | en
   vigente_desde: AAAA-MM-DD
   responsable: quien-edito   # recomendado, para auditoría
   ---
   ```

3. Los cambios solo son visibles tras reindexar (idempotente por hash:
   archivos sin cambios no consumen embeddings).

## Reindexar (tres caminos)

| Camino | Cuándo |
|---|---|
| `uv run poe ingest [--force] [--tenant <id>]` | tú, desde tu terminal |
| `POST /api/admin/corpus/<tenant>/reindex?force=` con header `X-Admin-Token` (panel `GET /api/admin/corpus/<tenant>/view`) | el dueño del restaurante, desde el panel |
| despliegue (post-release check) | junto con tag de release |

El reindex consume la API de Gemini: con la caché de embeddings activa,
solo los chunks nuevos o cambiados llaman a la API.

## Corpus por tenant (fase 6 PR 4)

Cada restaurante tiene su corpus en `TENANTS_JSON` → `corpus_root`.
El tenant por defecto usa la raíz `corpus/`.

Al declarar un tenant con un `corpus_root` que no existe, **la
aplicación no arranca** (fail fast). El default `demo` siempre existe.

## Verificación tras el cambio

```bash
uv run poe ingest --tenant demo # o el tenant en concreto
uv run poe test && uv run poe eval
```

El eval es la puerta: ningún cambio de corpus se declara "terminado"
sin `recall@5 >= baseline` — una mala edición (secciones mal puestas)
mata la recuperación más rápido que cualquier cambio de código.

## Cómo onboarding de restaurante nuevo (resumen)

1. Crea su corpus root (copia de la plantilla) y edita sus contenidos.
2. Añádelo a `TENANTS_JSON` con su `corpus_root` (y su KalendMe si tiene agenda):
   arranque sin error ⇒ listo.
3. `uv run poe ingest --tenant <id>` (primer reindex).
4. `poe eval` para ver el baseline por tenant.
5. Entrega las dos líneas del embed con su `X-Tenant` (docs/widget-embed.md).
