# Checklist de pull request

> Usar antes de abrir o mergear un PR. Si algo no aplica, tacharlo con una razón.

## Alcance

- [ ] Un solo tema; si hay refactor y feature, están separados.
- [ ] La rama nace de la base correcta (`feature/*`, `fix/*`, `docs/*` desde
      `develop`; `hotfix/*` desde `main`).
- [ ] El nombre de la rama describe el cambio.
- [ ] El diff no incluye archivos generados, logs, `.env` ni datos reales.

## Commits

- [ ] Mensajes en Conventional Commits.
- [ ] Un commit por archivo, salvo pares atómicos.
- [ ] El cuerpo explica el por qué, no el diff.
- [ ] No hay commits `WIP` ni fixups sin squash (cuando el proyecto lo permita).

## Validación

- [ ] `npm ci` desde cero.
- [ ] `npm run build` (y `typecheck`/`lint` si existen).
- [ ] `npm test` en verde.
- [ ] `npm run migrate` probado (si hay cambios de esquema).
- [ ] La suite de integración usa la base de test, no la de desarrollo.
- [ ] Se probó el flujo manual descrito en el PR.

## Arquitectura

- [ ] La dependencia va hacia adentro (`routes → controllers → services → repositories`).
- [ ] El controller no accede a la base ni a SQL.
- [ ] El service no importa Express.
- [ ] Las dependencias nuevas se inyectan desde el composition root.
- [ ] La entrada está validada con el schema correspondiente.
- [ ] Los errores usan `AppError` y el handler central.
- [ ] El SQL es parametrizado; las transacciones están en el service.

## Datos y operación

- [ ] La migración es compatible hacia atrás y es idempotente.
- [ ] La paginación tiene límite máximo y orden estable.
- [ ] Los jobs nuevos son idempotentes y tienen reintentos acotados.
- [ ] La configuración nueva está validada al arrancar y documentada en `.env.example`.
- [ ] No se exponen paneles internos ni endpoints de admin sin autenticación.

## Documentación

- [ ] Se actualizó la spec o el README correspondiente.
- [ ] Se registró una decisión en `docs/decisions/` si cambió la arquitectura.
- [ ] El índice de documentación refleja el estado real.

## Merge

- [ ] CI verde.
- [ ] Al menos un reviewer aprobó.
- [ ] Merge commit (`--no-ff`), nunca squash ni rebase.
- [ ] `develop` se actualizó y quedó verde después del merge.
