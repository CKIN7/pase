# Arquitectura

> **Alcance:** capas, puertos, composition root, validación, errores, persistencia y tests · **Revisión:** 2026-11-23

Reglas para que el código siga siendo testeable cuando entren canales, proveedores y
tenants nuevos. No impone framework: impone una **dirección de dependencias** y un
lugar para cada responsabilidad.

## Contexto del proyecto

- Composition root: `backend/app/bootstrap.py` → `create_app(settings, deps=None)`.
- Capas: `api/` → `core/` → `ports/` → `providers/`.
- Validación: Pydantic v2 en el borde y en la salida estructurada del LLM.
- Errores: `core/errors.py` (`AppError`) + handler central en `create_app`.
- Persistencia: SQLAlchemy + Alembic. SQLite en local, PostgreSQL en producción.
- Vector: Qdrant detrás de `VectorStore`; el core nunca lo importa.
- Tests: pytest + `pytest-asyncio`; Qdrant real en integración.

---

## Principios

1. **Dependencias hacia adentro.** Lo externo conoce lo interno, nunca al revés.
2. **Un lugar para componer.** Solo `bootstrap.py` instancia dependencias.
3. **Contratos explícitos.** Nada cruza una capa sin tipo y validación.
4. **Falla rápido.** Config y capacidades de proveedor se validan al arrancar.
5. **El LLM propone, el código valida.** Ninguna garantía del producto depende del
   comportamiento del modelo.
6. **Cambios pequeños.** Una responsabilidad por archivo y por commit.

## Capas

| Capa | Responsabilidad | Puede importar | No debe |
|---|---|---|---|
| `api/` | routers, dependencias HTTP, SSE | `core/`, schemas | SDKs, SQL, lógica |
| `core/` | casos de uso, RAG, reservas, citas | `ports/`, dominio | FastAPI, SDKs, ORM, `httpx` |
| `ports/` | `Protocol` de LLM, Embedding, VectorStore, Scheduling, Repositorio | stdlib, dominio | implementaciones |
| `providers/` | adaptadores concretos + `registry.py` | SDKs, `ports/` | lógica de negocio |
| `channels/` | traducir entrada/salida de cada canal | `core/`, `ports/` | lógica de negocio |
| `bootstrap.py` | composición y wiring | todo | lógica de negocio |

```
HTTP → api/ → core/ → ports/ → providers/ → (Gemini, Qdrant, Calendly, DB)
                  ↘ dominio puro
```

Reglas concretas:

- Un router **no** construye un `VectorStore` ni un cliente de LLM.
- Un caso de uso **no** importa `fastapi`, `Request` ni `Response`.
- Un proveedor **no** decide si una operación es válida; solo traduce.
- `core/` no conoce variables de entorno: recibe un objeto `Settings` ya validado.

### Frontera verificada por test

`tests/architecture/test_import_boundaries.py` falla si `core/` importa `google`,
`openai`, `httpx`, `fastapi`, `qdrant_client` o `sqlalchemy`. La regla no es una
convención: es un check.

## Composition root

```python
def create_app(settings: Settings, deps: Deps | None = None) -> FastAPI:
    deps = deps or build_deps(settings)
    app = FastAPI()
    app.include_router(chat_router(deps.orchestrator))
    return app
```

- Inyección por constructor; nada de singletons importados.
- `deps` opcional para tests (fakes en memoria, sin red).
- `listen`, conexiones y señales de cierre viven fuera de `create_app`.
- El arranque **valida capacidades**: si el proveedor elegido no soporta salida
  estructurada, falla con mensaje claro en vez de degradar en silencio.

## Validación y contratos

- Validar en el borde: body, query, params y headers.
- Un schema por caso de uso; no reutilizar el de creación para actualización.
- Derivar tipos del schema, sin duplicar definiciones.
- Normalizar antes de persistir (trim, emails en minúscula, fechas ISO, `locale`).
- La salida del LLM se valida contra JSON Schema y, si falla, se repara una vez.
- No confiar en el cliente para `tenant_id`: se resuelve desde configuración o token.

## Errores

- `AppError` con `code` estable y `status` explícito para errores de negocio.
- Handler central: `AppError` → su status, validación → 422, proveedor caído → 503,
  desconocido → 500.
- Al cliente, mensaje seguro y `trace_id`; el detalle va al log.
- Errores esperados (umbral no alcanzado, sin contexto) **no** son 500 ni se loguean
  como críticos.
- El proveedor de LLM caído degrada con mensaje honesto; no rompe el chat.

## Persistencia

- SQL parametrizado; ORM sin interpolación de input.
- Transacciones en el caso de uso, no en el router.
- Repositorios devuelven tipos de dominio, no filas ni dicts del driver.
- Paginación obligatoria en listados, con límite máximo y orden estable.
- Ingesta idempotente: `document.hash` decide si se reindexa.
- Nombres de colección de Qdrant: `chunks_<tenant>_<modelo>_<dim>`, para que cambiar de
  modelo no corrompa el índice.

## Configuración

- `pydantic-settings` con validación al arrancar; sin `os.environ` disperso.
- Valores por defecto solo para local; nunca para secretos.
- Variables nuevas se documentan en `.env.example` en el mismo commit.
- Los parámetros de recuperación **no** son variables de entorno sueltas: viven en
  `core/rag/params.py` y se sobrescriben por tenant desde configuración.

## Testing

| Nivel | Qué prueba | Dónde | Coste |
|---|---|---|---|
| Unitario | chunking, RRF, umbrales, validador de citas, máquina de estados, router | junto al módulo | ms |
| Integración | endpoint + Qdrant en contenedor | `tests/integration/` | s |
| Contrato | cada proveedor contra la misma suite | `tests/contract/` | requiere key o cassettes |
| Evaluación | 40 preguntas doradas con métricas | `eval/` | fixtures grabadas |

Reglas:

- Sin red en tests unitarios; los proveedores se sustituyen por fakes.
- Cada test crea sus datos; no depende del orden.
- Sin `sleep`: esperar condiciones.
- Un test que falla describe el comportamiento esperado, no la implementación.
- No se mockea lo que se quiere probar: se mockean los bordes externos.

## Anti-patrones

| Anti-patrón | Por qué duele | Alternativa |
|---|---|---|
| `core/` importa `google.genai` | acopla el dominio a un proveedor | `ports/` + adaptador |
| Router que llama al vector store | rompe la dirección y el test | caso de uso |
| `Settings()` global importado | tests no configurables | inyección |
| Umbral de retrieval hardcodeado | no se puede ajustar por tenant | `params.py` |
| Prompt inline en el código | no versionable ni evaluable | `core/prompts/vN.md` |
| El modelo decide disponibilidad | reservas imposibles de auditar | enlace de Calendly |
| Cita generada sin validar | alucinación visible al cliente | validador determinista |
| Reindexar sin cambiar de colección | mezcla de vectores incompatibles | nombre con modelo y dim |

## Cómo evaluar un cambio

- [ ] ¿La dependencia va hacia adentro?
- [ ] ¿La instancia se crea en `bootstrap.py`?
- [ ] ¿El contrato está validado y tipado?
- [ ] ¿Los errores usan `AppError` y el handler central?
- [ ] ¿Hay test en la capa correcta?
- [ ] ¿La config nueva está validada y documentada en `.env.example`?
- [ ] ¿Alguna garantía depende del criterio del LLM? (si sí: moverla a código)
