# Contribución

> **Alcance:** ramas, commits, PRs, releases y hotfixes · **Revisión:** 2026-11-23

Proceso para integrar cambios sin reescribir historia ni romper releases. Modelo
**trunk-based**: una sola rama de integración (`main`) y ramas de vida corta.

## Contexto del proyecto

- Módulos: `backend/` (Python), `web/` y `widget/` (Node), `packages/contract/`.
- Runner: `uv run poe <tarea>` para backend; `pnpm -C <dir>` para front.
- Validación local: `uv run poe lint && uv run poe test && pnpm -C web build && uv run poe eval`.
- Ramas: `main`, `feat/fase-N-<slug>`, `fix/*`, `docs/*`, `chore/*`, `hotfix/*`.
- **No hay `develop`.** Se eliminó a propósito: con una persona manteniendo el repo,
  añade ceremonia sin aislar riesgo.
- **Fase = rama con commits atómicos, merge `--no-ff` a `main`** (ver "Rama por fase",
  más abajo).

---

## Principios

1. **Historia legible:** cada PR cuenta una cosa.
2. **Commits atómicos:** un commit por cambio lógico; el repo compila en cada commit.
3. **Ramas cortas:** máximo 2–3 días. Si crece, se parte.
4. **Lo publicado no se reescribe:** sin force-push sobre `main`.
5. **Verde antes de integrar:** lint, tests, build y evaluación.

## Ramas

| Rama | Nace de | Destino | Propósito |
|---|---|---|---|
| `main` | — | — | siempre desplegable; solo recibe merges de fase o PRs |
| `feat/fase-N-<slug>` | `main` | `main` (merge `--no-ff`) | el trabajo de una fase completa, PR por pieza dentro |
| `fix/<slug>` | `main` | `main` | corrección puntual |
| `docs/<slug>` | `main` | `main` | documentación |
| `chore/<slug>` | `main` | `main` | tooling, deps, CI |
| `hotfix/<slug>` | tag en producción | `main` | corrección crítica |

```text
feat/fase-N ──●──●──●──► merge --no-ff ──► main ──► tag vX.Y.Z
```

- `main` protegida: PR obligatorio, checks verdes, sin push directo ni force-push.
- Una rama, un tema. Nombres en `kebab-case`, sin fechas ni nombres de personas.

## Commits

Conventional Commits.

```text
<tipo>(<ámbito>): <resumen en imperativo, ≤72 caracteres>

Por qué del cambio, no el diff.

Refs: ADR-0003, issue #12
```

Tipos: `feat`, `fix`, `refactor`, `test`, `docs`, `chore`, `ci`, `perf`, `build`,
`eval` (cambio en dataset o runner de evaluación).

Reglas:

- **Un commit por cambio lógico**, no por archivo. Un cambio que toca `params.py` y su
  test es un commit porque separarlos deja un commit rojo.
- El cuerpo explica el **por qué**; el diff ya explica el qué.
- Sin `WIP`, `fixes`, `stuff`. Sin mezclar refactor con cambio funcional.
- Archivos generados y lockfiles acompañan al commit que los origina.

## Flujo

### Rama por fase (el flujo por defecto de este proyecto)

Cada fase es una rama con commits atómicos; `main` solo recibe fases completas:

1. `git switch main && git pull --ff-only`
2. `git switch -c feat/fase-N-<slug>`
3. Implementar la fase a golpe de **commit por pieza**: cada PR del plan se convierte
   en uno o más commits Conventional en la rama. `main` no toca nada hasta el cierre.
4. Validar en la rama (ver "Validación" más abajo).
5. Cerrar la fase: **merge `--no-ff` a `main`** conservando todo el historial de la
   rama. Nunca squash una rama de fase: la trazabilidad pieza a pieza es el objetivo.
6. Avisar para el tag `v0.N.0` y borrar la rama tras el tag.

```text
*   Merge branch 'feat/fase-1-corpus-ingesta'
|\
| * eval: dataset dorado y runner de recall@5
| * feat(api): /api/search de diagnóstico
| * feat(providers): qdrant, gemini embeddings y caché
| * feat(rag): retrieval híbrido bm25 + rrf + params
| * feat(rag): chunking con breadcrumb y metadatos
| * feat(corpus): 14 documentos es/en con frontmatter
|/
```

### Cambios sueltos (fuera de fase)

Para un fix, doc o chore pequeño, rama corta y squash merge (un tema, un commit).

## Validación

Antes de cerrar cualquier rama o merge:

```bash
uv sync
uv run poe lint            # ruff + mypy + fronteras de import
uv run poe test            # unitarias + integración
pnpm -C web build          # y pnpm -C web test si tocaste front
uv run poe eval            # obligatorio si tocas corpus, prompt, modelo o retrieval
```

## Pull requests

Plantilla mínima:

```markdown
## Qué cambia
## Por qué
## Cómo probarlo
## Evaluación            <!-- obligatorio si toca RAG -->
| métrica | antes | después |
|---|---|---|
| recall@5 | 0.81 | 0.84 |

## Checklist
- [ ] lint, tests y build en verde
- [ ] `poe eval` sin regresión
- [ ] `.env.example` actualizado si hay config nueva
- [ ] ADR si cambió una decisión de arquitectura
- [ ] sin secretos ni datos reales
```

- Un tema por PR (o por commit dentro de una rama de fase). Diff objetivo < 400
  líneas; si pasa, partir.
- El PR no sustituye la validación local.
- Un PR o commit que toca `core/prompts/`, `core/rag/params.py`, `corpus/` o el modelo
  **sin tabla de evaluación se rechaza**, aunque el código sea impecable.

## Releases

Semver `MAJOR.MINOR.PATCH`:

- `MAJOR`: cambio incompatible de API o de contrato con el front.
- `MINOR`: funcionalidad compatible.
- `PATCH`: corrección.

```bash
# 1. versión (fuente única: pyproject.toml)
uv version X.Y.Z
git commit -am "chore: release vX.Y.Z"
git push origin main

# 2. tag anotado sobre main
git tag -a vX.Y.Z -m "Release vX.Y.Z: descripción"
git push origin vX.Y.Z      # nunca --tags

# 3. imagen con tag inmutable
#    ghcr.io/<owner>/<repo>:sha-<full> y :X.Y.Z
```

- La versión del front se alinea con la del backend; el contrato compartido es el que
  manda y va versionado en `packages/contract/package.json`.
- Si el release cambia el formato de `OutboundMessage`, es `MAJOR` y el widget debe
  poder convivir con la versión anterior durante el despliegue.

## Hotfixes

Solo para errores críticos en producción.

1. Rama desde el tag en producción: `git switch -c hotfix/<slug> vX.Y.Z`
2. Corrección + bump de parche al final, en commit aparte.
3. Validar igual que un release.
4. PR a `main`, squash, tag `vX.Y.(Z+1)`.
5. Migración **compatible hacia atrás**: producción la aplica ya; no hay rama de
   integración donde probarla antes.

## Docs-only

- Se puede saltar el CI pesado con `[skip ci]` **solo** en cambios exclusivamente
  documentales.
- Nunca en código, tests, migraciones, workflows ni corpus (el corpus dispara eval).

## Reglas duras

- No commits directos a `main`: solo merges de rama de fase o PRs de cambio suelto.
- **Nunca squash una rama de fase**: el historial pieza a pieza es trazabilidad, no
  ruido.
- No reescribir commits publicados ni `push --force`.
- Nunca commitear `.env`, credenciales ni datos reales de clientes.
- Nunca mergear con `poe eval` en rojo.
- El corpus y los prompts son código a efectos de revisión: se revisan igual.

## Adaptación si el equipo crece

- Con 2+ personas, añadir revisión obligatoria de otro (no auto-merge).
- Si aparece necesidad de preproducción estable, introducir `develop` **entonces**, no
  antes: el coste es real y hoy no compra nada.
