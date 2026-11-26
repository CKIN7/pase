---
name: Contributing
description: Ramas, commits, PRs, releases y hotfixes con modelo trunk-based y puerta de evaluación. Úsala al crear ramas, commitear, abrir PRs, cortar releases o resolver hotfixes.
---

# Contribución

Resumen accionable. **Fuente de verdad:** `playbook/contributing.md`.

## Cuándo usarla

- Crear rama, agrupar commits, integrar trabajo.
- Abrir PR, cortar release o resolver hotfix.
- Decidir si un cambio puede llevar `[skip ci]`.

No la uses para diseño de código (`architecture`) ni para corpus y prompts (`rag`).

## No negociable

- **No hay `develop`.** Trunk-based con rama por fase: `feat/fase-N-<slug>` con
  commits atómicos, y **merge `--no-ff` a `main` al cerrar la fase**, conservando todo
  el historial de la rama. Nunca squash una rama de fase.
- Cambios sueltos (fix/doc/chore pequeño): rama corta y squash.
- `main` protegida: sin push directo ni force-push.
- **Un commit por cambio lógico**, no por archivo; el repo compila en cada commit.
- Conventional Commits; el cuerpo explica el **porqué**.
- Sin reescribir historia publicada.
- Nunca commitear `.env`, credenciales ni datos reales.
- **PR que toca `corpus/`, `core/prompts/`, `core/rag/params.py` o el modelo sin
  `poe eval` y tabla de métricas: se rechaza.**

## Decisión rápida de rama

| Cambio | Rama | Base |
|---|---|---|
| Feature | `feat/<slug>` | `main` |
| Fix | `fix/<slug>` | `main` |
| Docs | `docs/<slug>` | `main` |
| Tooling / deps | `chore/<slug>` | `main` |
| Crítico en producción | `hotfix/<slug>` | tag en producción |

## Flujo por fase

```bash
git switch main && git pull --ff-only
git switch -c feat/fase-N-slug
# commit por pieza de la fase
uv run poe lint && uv run poe test && uv run poe eval
git push -u origin HEAD
git switch main && git merge --no-ff feat/fase-N-slug   # conserva el historial
git push origin main
# tag v0.N.0 al cerrar → borrar rama
```

## Cambios sueltos

Rama corta + squash merge (un tema, un commit en `main`).

## Release

1. `uv version X.Y.Z` y alinear `web` y `packages/contract`.
2. Commit `chore: release vX.Y.Z`.
3. PR a `main` con checks verdes.
4. `git tag -a vX.Y.Z -m "..."` y `git push origin vX.Y.Z`.
5. Imagen con tags `sha-<full>` y `X.Y.Z`.

## Hotfix

1. Rama desde el tag en producción; corrección; bump de parche al final.
2. PR a `main`, checks verdes, squash.
3. Tag `vX.Y.(Z+1)`; borrar la rama.
4. Migración compatible hacia atrás.

## Docs-only

`[skip ci]` solo para documentación pura. Nunca en código, tests, migraciones, workflows
ni `corpus/` (el corpus dispara evaluación).

## Referencias

| Necesito... | Documento |
|---|---|
| Reglas completas | `playbook/contributing.md` |
| Checklist pre-merge | `playbook/checklists/pull-request.md` |
| Checklist de release | `playbook/checklists/release.md` |

## Verificación

```bash
git status --short
git log --oneline --graph -10
```
