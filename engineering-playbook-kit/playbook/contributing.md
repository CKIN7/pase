# Contribución

> **Tipo:** Guía · **Alcance:** ramas, commits, PRs, releases y hotfixes · **Revisión:** 2026-11-15

Proceso por defecto para integrar cambios sin reescribir historia ni romper releases.
Está pensado para equipos chicos y repos con una rama de release separada. Si el
proyecto usa trunk-based development, conservar las reglas de commits, PRs y tags y
descartar `develop`.

## Contexto del proyecto

> **Adaptar al copiar el kit.**
>
> - Aplicación: `source/` — Node 24 + TypeScript + Express 5.
> - Paquete y comandos: `source/package.json`.
> - Validación local: `npm ci`, `npm run build`, `npm test`, `npm run migrate`.
> - Ramas: `main`, `develop`, `feature/*`, `fix/*`, `docs/*`, `hotfix/*`.

---

## Principios

1. **Historia legible:** cada merge cuenta qué feature entró y cuándo.
2. **Un cambio por commit:** commits atómicos, con un motivo claro.
3. **Integración explícita:** se integra con merge commit, nunca con squash ni rebase.
4. **Lo publicado no se reescribe:** no force-push sobre ramas compartidas.
5. **Verde antes de integrar:** build, tests y migraciones pasan en local y en CI.

## Modelo de ramas

| Rama | Nace de | Se integra en | Propósito |
|------|---------|---------------|-----------|
| `main` | — | — | Releases estables y hotfixes. Solo recibe PRs. |
| `develop` | `main` | `main` (PR de release) | Integración continua del trabajo. |
| `feature/*` | `develop` | `develop` | Nueva funcionalidad. |
| `fix/*` | `develop` | `develop` | Corrección no urgente. |
| `docs/*` | `develop` | `develop` | Cambios solo documentales. |
| `hotfix/*` | `main` | `main` (PR) y luego `develop` | Corrección crítica en producción. |

```text
Release programado:
  develop ──●──●──●──●──► PR ──► main ──► tag vX.Y.Z

Hotfix:
  main ──► hotfix/x ──► PR ──► main ──► tag vX.Y.Z ──► merge main ──► develop
```

Reglas:

- `main` está protegida: PR obligatorio, checks obligatorios y merge commits
  habilitados.
- `develop` no recibe PRs: se integra en local con `--no-ff` y se pushea.
- No se borran ramas, salvo `hotfix/*` ya tagueadas y sincronizadas en `develop`.
- Una rama, un tema. Si el cambio crece, se parte en varias ramas.

### Nombres de rama

```text
feature/<slug-corto>     feature/recommendation-feedback
fix/<slug-corto>         fix/rate-limit-fail-open
docs/<slug-corto>        docs/engineering-playbook
hotfix/<slug-corto>      hotfix/login-500
```

`kebab-case`, sin nombres de personas ni fechas. El idioma debe ser consistente en
todo el repositorio.

## Commits

Formato: Conventional Commits.

```text
<tipo>(<ámbito opcional>): <resumen en imperativo>

<por qué del cambio, si no es obvio>

<referencias: HU-12, ADR-0002, issue #123>
```

| Tipo | Uso |
|------|-----|
| `feat` | funcionalidad nueva |
| `fix` | corrección de comportamiento |
| `refactor` | cambio interno sin cambio funcional |
| `test` | tests |
| `docs` | documentación |
| `chore` | tooling, dependencias, versiones |
| `ci` | workflows |
| `perf` | rendimiento |
| `build` | build, Docker, empaquetado |

Reglas:

- Un commit por archivo creado o modificado, salvo pares atómicos
  (`package.json` + `package-lock.json`, lockfiles, snapshots generados).
- El resumen no termina en punto y cabe en ~72 caracteres.
- El cuerpo explica el **por qué**, no repite el diff.
- No hay commits `WIP`, `fixes`, `stuff` ni merges de trabajo ajeno a la rama.
- No mezclar refactor y cambio funcional en el mismo commit.

## Flujo de trabajo

1. Actualizar la rama base y crear la rama:

   ```powershell
   git switch develop
   git pull --ff-only
   git switch -c feature/nombre-corto
   ```

2. Implementar con commits atómicos.

3. Validar en local **antes** de integrar:

   ```powershell
   npm ci
   npm run build
   npm test
   npm run migrate
   ```

   Si el repo tiene `typecheck` o `lint`, correrlos también.

4. Integrar en `develop` con merge commit:

   ```powershell
   git switch develop
   git pull --ff-only
   git merge --no-ff feature/nombre-corto -m "Merge branch 'feature/nombre-corto' into develop"
   git push origin develop
   ```

5. Esperar CI verde en `develop`. Si falla, corregir en la rama de origen y volver a
   integrar; no dejar `develop` roto.

## Pull requests

- El único PR estructural es `develop` → `main` (release). Los PRs de `hotfix/*` van a
  `main`.
- PRs pequeños: un tema, al menos un reviewer, descripción con contexto y plan de
  prueba.
- El PR no reemplaza la validación local ni el CI de `develop`.
- Merge con merge commit. Nunca squash, nunca rebase.
- No borrar automáticamente la rama head del PR si es `develop`.

Plantilla mínima:

```markdown
## Qué cambia
...

## Por qué
...

## Cómo probarlo
1. ...

## Checklist
- [ ] build y tests en verde
- [ ] migraciones probadas (si aplica)
- [ ] docs actualizadas
- [ ] sin secretos ni datos reales
```

## Releases

Semver `MAJOR.MINOR.PATCH`:

- `MAJOR`: cambio incompatible de API o de datos.
- `MINOR`: funcionalidad compatible.
- `PATCH`: corrección compatible.

1. Subir la versión en `develop`:

   ```powershell
   cd source
   npm version X.Y.Z --no-git-tag-version
   git add package.json package-lock.json
   git commit -m "chore: release vX.Y.Z"
   git push origin develop
   ```

2. Abrir un PR de `develop` a `main`.
3. Esperar los checks requeridos (`build`, `test`, `migrations`).
4. Fusionar con merge commit. Nunca squash ni rebase.
5. Crear el tag anotado sobre el merge commit:

   ```powershell
   git switch main
   git pull --ff-only
   git tag -a vX.Y.Z -m "Descripción del release"
   git push origin vX.Y.Z
   ```

   No usar `git push --tags`: subiría todos los tags locales.

6. Sincronizar `develop` con `main`:

   ```powershell
   git switch develop
   git merge --ff-only main
   git push origin develop
   ```

## Hotfixes

Solo para errores críticos en producción que no pueden esperar al próximo release.

1. Crear la rama desde `main`:

   ```powershell
   git switch main
   git pull --ff-only
   git switch -c hotfix/nombre-del-error
   ```

2. Corregir con commits atómicos.
3. Subir la versión de parche. `package.json` y `package-lock.json` van juntos:

   ```powershell
   cd source
   npm version X.Y.Z --no-git-tag-version
   git add package.json package-lock.json
   git commit -m "chore: release vX.Y.Z (hotfix)"
   ```

   El bump va al final. Si dos hotfixes corren en paralelo, el que mergea segundo
   rehace este commit con la versión siguiente antes de abrir el PR.

4. Validar antes de tocar `main`:

   ```powershell
   npm ci
   npm run build
   npm test
   npm run migrate
   ```

5. Abrir un PR de `hotfix/*` a `main`. El push de la rama no dispara CI, pero el PR sí
   ejecuta los checks. Fusionar con merge commit.

6. Etiquetar el merge commit ya integrado:

   ```powershell
   git switch main
   git pull --ff-only
   git tag -a vX.Y.Z -m "Hotfix vX.Y.Z: descripción"
   git push origin vX.Y.Z
   ```

7. Sincronizar `develop` desde `main`. Como `develop` ya divergió, el merge es
   `--no-ff`:

   ```powershell
   git switch develop
   git pull --ff-only
   git merge --no-ff main -m "Merge branch 'main' into develop (sync hotfix vX.Y.Z)"
   git push origin develop
   ```

8. Borrar la rama. Es la única excepción a la regla de no borrar ramas:

   ```powershell
   git branch -d hotfix/nombre-del-error
   git push origin --delete hotfix/nombre-del-error
   ```

Si el hotfix toca migraciones, la migración tiene que ser compatible hacia atrás:
producción la aplica sobre `main` y `develop` la recibe después por el merge de
sincronización. Ver [`devops.md`](./devops.md#migraciones).

## CI para cambios de documentación

Para cambios exclusivamente documentales se puede evitar el CI del push a `develop`
con `[skip ci]` en el mensaje del merge commit:

```powershell
git switch develop
git pull --ff-only
git merge --no-ff docs/mi-cambio -m "Merge branch 'docs/mi-cambio' into develop [skip ci]"
git push origin develop
```

Esto no evita el CI del PR `develop` → `main`. Si el HEAD de `develop` sigue siendo el
merge commit con `[skip ci]`, GitHub también omite el workflow del PR y los checks
requeridos quedan pendientes, bloqueando el merge. Antes del PR, el HEAD debe ser un
commit sin esa instrucción.

No usar este atajo en código, tests, migraciones ni workflows.

## Reglas duras

- No hacer commits directos a `main`; solo recibe merge commits vía PR.
- No usar squash ni rebase para integrar.
- Un commit por archivo, salvo pares atómicos.
- No reescribir commits ya publicados.
- No usar `git push --force` en `develop` ni en `main`.
- No borrar ramas existentes, salvo `hotfix/*` ya tagueadas y sincronizadas.
- Mantener los checks de CI en verde antes de cada release y cada hotfix.
- Nunca commitear `.env`, credenciales ni datos reales.

## Adaptación a otro proyecto

- Cambiar `source/` por la ruta real de la aplicación y los comandos por los del
  gestor de paquetes correspondiente (`pnpm`, `yarn`, `uv`, `cargo`, etc.).
- Si no hay `develop`, usar `feature/*` → `main` con PR y conservar tags y hotfixes.
- Si el proyecto es un monorepo, definir el alcance de cada rama y prefijar los
  commits con el paquete (`feat(api): ...`, `fix(web): ...`).
- Ajustar qué checks son obligatorios en la protección de `main`.
