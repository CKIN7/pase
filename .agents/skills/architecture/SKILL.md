---
name: Architecture
description: Capas, puertos y adaptadores, composition root, validación, errores, persistencia y tests de Pase. Úsala al añadir endpoints, casos de uso, proveedores o tests, y al revisar si un cambio respeta la dirección de dependencias.
---

# Arquitectura

Resumen accionable. **Fuente de verdad:** `playbook/architecture.md`. Abrir solo la
sección necesaria.

## Cuándo usarla

- Añadir endpoint, caso de uso, proveedor, repositorio o test.
- Decidir en qué capa va un cambio.
- Evaluar si una dependencia rompe la dirección permitida.

## Dirección

```text
api/ → core/ → ports/ → providers/ → (Gemini, Qdrant, Calendly, DB)
              ↘ dominio puro
```

| Capa | Hace | No hace |
|---|---|---|
| `api/` | routers, HTTP, SSE | SDKs, SQL, lógica |
| `core/` | casos de uso, RAG, reservas, citas | FastAPI, SDKs, ORM, `httpx` |
| `ports/` | `Protocol` | implementaciones |
| `providers/` | adaptar SDK | lógica de negocio |
| `bootstrap.py` | composición | lógica |

## No negociable

- `core/` no importa `google`, `openai`, `httpx`, `fastapi`, `qdrant_client`,
  `sqlalchemy`. Lo verifica `tests/architecture/test_import_boundaries.py`.
- Un único composition root: `create_app(settings, deps)` en `bootstrap.py`.
- Dependencias por constructor; sin singletons globales.
- Pydantic en el borde; salida del LLM validada contra JSON Schema con una reparación.
- `AppError` + handler central; nunca stack ni SQL al cliente.
- `tenant_id` se resuelve en servidor.
- Toda garantía del producto se valida en código, no en el prompt.

## Flujo para un cambio

1. Identificar la capa; si toca varias, justificar el límite.
2. Definir el contrato (schema/tipo) antes de implementar.
3. Inyectar desde `bootstrap.py`.
4. Regla en `core/`, persistencia en `providers/`.
5. Test en la capa correcta: unitario para lógica, integración para endpoint.
6. Verificar dirección de dependencias.

## Anti-patrones

| Anti-patrón | Alternativa |
|---|---|
| `core/` importa `google.genai` | `ports/` + adaptador |
| Router que usa el vector store | caso de uso |
| `Settings()` global | inyección |
| Umbral hardcodeado | `core/rag/params.py` |
| Prompt inline | `core/prompts/vN.md` |
| El modelo decide disponibilidad | enlace de Calendly |

## Referencias

| Necesito... | Documento |
|---|---|
| Capas completas, errores, persistencia | `playbook/architecture.md` |
| Pipeline RAG y evaluación | `playbook/rag.md` |
| Checklist pre-merge | `playbook/checklists/pull-request.md` |

## Verificación

```bash
uv run poe lint
uv run poe test
```
