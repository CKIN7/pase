---
name: Contributing
description: Proceso de contribución del repo: ramas, commits, PRs, releases, hotfixes y docs-only. Úsala al crear ramas, commitear, mergear, abrir PRs, cortar un release o resolver un hotfix.
---

# Contribución

Resumen accionable del proceso. **Fuente de verdad:** `playbook/contributing.md`
(desde la raíz del repo). Abrir solo la sección que haga falta.

## Cuándo usarla

- Crear una rama, agrupar commits o integrar trabajo en `develop`.
- Abrir un PR, cortar un release o resolver un hotfix.
- Decidir si un cambio puede usar `[skip ci]`.

No usarla para decidir el diseño del código: eso es la skill `architecture`.

## Reglas no negociables

- `main` protegida: solo PRs, merge commits y checks verdes.
- `develop` es integración: merge local `--no-ff`, no PRs hacia ella.
- Nada de squash ni rebase para integrar.
- Un commit por archivo, salvo `package.json` + `package-lock.json`.
- No reescribir historia publicada ni force-push en `develop`/`main`.
- No borrar ramas, salvo `hotfix/*` ya tagueadas y sincronizadas.
- Nunca commitear `.env`, credenciales ni datos reales.

## Decisión rápida de rama

| Cambio | Rama | Base | Destino |
|--------|------|------|---------|
| Feature | `feature/<slug>` | `develop` | `develop` |
| Fix no urgente | `fix/<slug>` | `develop` | `develop` |
| Solo documentación | `docs/<slug>` | `develop` | `develop` |
| Error crítico en prod | `hotfix/<slug>` | `main` | `main` + sync a `develop` |

## Flujo

1. `git switch develop && git pull --ff-only`
2. `git switch -c <tipo>/<slug>`
3. Commits atómicos en Conventional Commits (`feat`, `fix`, `docs`, `chore`, `ci`...).
4. Validar: `npm ci && npm run build && npm test && npm run migrate`.
5. `git switch develop && git pull --ff-only`
6. `git merge --no-ff <rama> -m "Merge branch '<rama>' into develop"`
7. `git push origin develop` y esperar CI verde.

## Release

1. `npm version X.Y.Z --no-git-tag-version` en `source/`.
2. Commit `chore: release vX.Y.Z` con `package.json` + `package-lock.json`.
3. PR `develop` → `main`, checks verdes, merge commit.
4. Tag anotado en `main`: `git tag -a vX.Y.Z -m "..."` y `git push origin vX.Y.Z`.
5. Sync `develop` con `main` (`--ff-only`).

## Hotfix

1. Rama desde `main`; corregir; bump de parche al final.
2. PR a `main`, checks verdes, merge commit.
3. Tag `vX.Y.Z`; sync a `develop` con `--no-ff`.
4. Borrar `hotfix/*` después del sync.
5. Migraciones compatibles hacia atrás.

## Docs-only y `[skip ci]`

- Solo para cambios exclusivamente documentales.
- `[skip ci]` en el merge commit hacia `develop`.
- No sirve para el PR `develop` → `main`: el HEAD debe ser un commit sin la
  instrucción antes de abrir el PR.
- Nunca en código, tests, migraciones ni workflows.

## Referencias (leer bajo demanda)

| Necesito... | Sección |
|-------------|---------|
| Diagramas y reglas de ramas | `playbook/contributing.md` → Modelo de ramas |
| Formato de commits | → Commits |
| Plantilla de PR | → Pull requests |
| Pasos de release | → Releases |
| Pasos de hotfix | → Hotfixes |
| Checklist pre-merge | `playbook/checklists/pull-request.md` |
| Checklist de release | `playbook/checklists/release.md` |

## Verificación

```powershell
git status --short
git log --oneline --graph -10
```
