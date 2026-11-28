# Fases y PRs

> **Alcance:** roadmap, secuencia de PRs y criterios de cierre · **Revisión:** 2026-11-23

**La fase es un hito, no una rama.** Una fase dura 2–4 días y se entrega en 5–8 PRs
pequeños. Una rama de cuatro días contradice la regla de ramas cortas.

```
Fase = milestone + etiqueta + varios PRs (≤400 líneas) + un tag al cerrar
PR   = un task → rama corta → squash a main → main desplegable
```

## Ciclo de una fase

1. Abrir el milestone `Fase N — <nombre>` y listar los PRs previstos como issues.
2. Cada issue → `feat/<slug>` desde `main` → commits atómicos → PR → squash.
3. `main` queda verde **y funcionando** tras cada PR, no solo al final.
4. Cerrar la fase: `playbook/checklists/release.md`, `uv version 0.N.0`, tag `v0.N.0`.
5. Actualizar ADR/README antes de abrir la siguiente fase.

Tags pre-1.0 como hitos de rollback y demo: `v0.1.0` … `v0.6.0`. `v1.0.0` = primer
release vendible al terminar la fase 6.

## Fase 0 — Esqueleto y contratos

**Estado:** completada · `v0.1.0` · 24 tests backend + 6 front

| PR | Contenido |
|---|---|
| 1 | Estructura backend, `pyproject`, `uv`, ruff/mypy |
| 2 | `Settings` con pydantic-settings + `.env.example` |
| 3 | `/health` y `/health/ready` |
| 4 | Contrato `InboundMessage`/`OutboundMessage` |
| 5 | Test de frontera de imports en `core/` |
| 6 | SPA Vite+React con `/api/chat` en modo eco |
| 7 | CI: lint, test, web |

**Cierre:** `poe dev` arranca Qdrant + API + web; lint, mypy y fronteras en verde.
**Tag:** `v0.1.0`

## Fase 1 — Corpus e ingesta

| PR | Contenido |
|---|---|
| 1 | Corpus ES y EN con frontmatter (partir si es grande) |
| 2 | Loader + chunking con breadcrumb + tests |
| 3 | Embeddings Gemini con caché SQLite |
| 4 | `VectorStore` Qdrant con colección versionada |
| 5 | BM25 + RRF + `params.py` |
| 6 | `/api/search` de diagnóstico |
| 7 | Eval de recall con 10 preguntas |

**Cierre:** `poe ingest` idempotente; top-6 con scores sensatos; recall@5 ≥ 0.75 con 10
casos (el umbral sube a 0.85 con 40 en la fase 3).
**Tag:** `v0.2.0`

## Fase 2 — Respuesta con citas

| PR | Contenido |
|---|---|
| 1 | Slice completo de **una** pregunta: prompt v1 → validación → cita en UI |
| 2 | `insufficient_context` y ruta "no consta" |
| 3 | Multipregunta y presupuesto de contexto |
| 4 | Errores de proveedor, reintentos y handoff |
| 5 | Evaluación de citas (`citation_validity`, `unsupported_claims`) |
| 6 | Reglas de alérgenos y su test dedicado |

**Cierre:** respuesta con fuentes clicables; cero citas inventadas en la suite.
**Tag:** `v0.3.0`

## Fase 3 — Evaluación formal

| PR | Contenido |
|---|---|
| 1 | Dataset de 40 casos por categoría |
| 2 | Runner y métricas + `baseline.json` |
| 3 | Job de CI con `EVAL_FIXTURES=replay` |
| 4 | Regrabado de fixtures (`eval:record`) y documentación |
| 5 | Puertas duras en CI |
| 6 *(opt)* | Normalización de la clave de caché de embeddings |

**Optimización candidata (solo si el volumen lo justifica):** la caché de
embeddings usa el texto crudo como clave, así que cada variante tipográfica de
una pregunta (tilde, mayúscula, espacio extra) paga su propia llamada de API la
primera vez. Normalizar antes de hashear (plegado de tildes NFD + `strip` +
minúsculas, mismo criterio que `_fold` en `eval/runner.py`) haría compartir
clave a variantes equivalentes. Es una decisión de parámetros: no se mergea sin
`poe eval` y sin verificar que el recall@5 no baja (la calidad no cambia — el
embedding es robusto a tildes y BM25 ya pliega —, pero la regla nº 6 manda).

**Cierre:** `poe eval` con tabla; un PR que baja 2 puntos se bloquea.
**Tag:** `v0.4.0`

## Fase 4 — Intención y reservas

| PR | Contenido |
|---|---|
| 1 | Router de intención con salida estructurada |
| 2 | Máquina de estados + persistencia de slots |
| 3 | Extracción y normalización de fecha/hora/personas |
| 4 | `CalendlyLinkProvider` + resumen de confirmación |
| 5 | `HANDOFF` (grupos, eventos, quejas) |
| 6 | Eval de reservas (`booking_slot_accuracy`, `false_availability`) |

**Cierre:** conversación completa hasta enlace de Calendly; `false_availability = 0`.
**Tag:** `v0.5.0`

## Fase 5 — Widget y multi-tenant

| PR | Contenido |
|---|---|
| 1 | Widget Vite+Preact con Shadow DOM |
| 2 | Script de carga + allowlist de dominios + CSP |
| 3 | `tenant_id` en modelo, repos y retrieval |
| 4 | Config por tenant y defaults |
| 5 | Test de aislamiento entre tenants |
| 6 | Documentación de incrustación |

**Cierre:** `<script>` funcionando en una web local; dos tenants aislados.
**Tag:** `v0.6.0`

## Fase 6 — Producto vendible

| PR | Contenido |
|---|---|
| 1 | Docker multi-stage (API + estáticos) |
| 2 | PostgreSQL + Alembic y migración inicial |
| 3 | Panel de trazas |
| 4 | Admin de corpus + runbook de reindexado |
| 5 | Rate limit, aviso RGPD, transparencia IA |
| 6 | Métricas, alertas de coste y despliegue documentado |

**Cierre:** deploy reproducible, rollback probado, panel usable.
**Tag:** `v1.0.0`

## Fases opcionales

| Fase | Contenido | Cuándo |
|---|---|---|
| 7 | Adaptadores email y WhatsApp | cuando un cliente lo pida |
| 8 | Reranker, Calendly API de pago, memoria, más idiomas | cuando la evaluación lo justifique |

La fase 8 no se planifica: se justifica con los números de la fase 3.

## Reglas de PR

- **Slice vertical primero.** El primer PR de una fase lleva un caso de principio a fin.
  Empezar por "el motor completo de prompts" son días sin ver nada.
- **`main` siempre funcionando.** Lo incompleto va tras flag (`FEATURE_BOOKING=off`) o no
  se mergea.
- **Un PR, un task**, ≤400 líneas, revisable en 20 minutos.
- **La puerta de evaluación solo aplica a PRs de RAG**, no a CSS.
- **Migraciones en PR separado** del código que las usa (expand → contract).
- **Corpus es código**: se revisa como lógica y, desde la fase 2, exige evaluación.
- **En solitario:** auto-merge permitido; la checklist hace de revisor y de registro.

## Riesgos por fase

| Fase | Riesgo | Mitigación |
|---|---|---|
| 1 | Chunking malo envenena el resto | eval de recall con 10 casos antes de seguir |
| 3 | Dataset demasiado fácil | incluir negativos, inyección y fuera de alcance |
| 4 | Fechas relativas mal resueltas | normalización determinista con tests por zona horaria |
| 6 | Multi-tenant retrofit | `tenant_id` desde el commit 1 |
