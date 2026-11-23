# Checklist de release y hotfix

> Usar antes de cortar un release programado o un hotfix.

## Antes del release

- [ ] `develop` está verde en CI.
- [ ] No hay PRs abiertos que deban entrar en este release.
- [ ] La versión sigue semver y el changelog está claro.
- [ ] `package.json` y `package-lock.json` bumpeados en el mismo commit.
- [ ] Migraciones probadas desde cero y sobre datos existentes.
- [ ] Rollback definido: tag/imagen anterior identificado.
- [ ] Backups recientes de la base y volúmenes.

## PR de release

- [ ] PR de `develop` a `main` con resumen de cambios.
- [ ] Checks `build`, `test` y `migrations` en verde.
- [ ] Merge commit, sin squash ni rebase.
- [ ] La rama `develop` no se borra automáticamente.

## Tag y publicación

- [ ] Tag anotado `vX.Y.Z` sobre el merge commit.
- [ ] Se pushea solo ese tag (`git push origin vX.Y.Z`), no `--tags`.
- [ ] La imagen se publica con tag inmutable (`sha-<full>` y `X.Y.Z`).
- [ ] `develop` se sincroniza con `main` y vuelve a quedar verde.

## Deploy

- [ ] Environment `production` aprobado.
- [ ] `pull` de la imagen con el tag inmutable.
- [ ] Migraciones one-shot aplicadas.
- [ ] `up -d --remove-orphans` completado.
- [ ] `GET /health/ready` responde 200 dentro del timeout.
- [ ] Logs sin errores nuevos durante los primeros minutos.
- [ ] Métricas de error y latencia estables.

## Hotfix

- [ ] La rama nace de `main`, no de `develop`.
- [ ] El bump de parche va en un commit aparte, al final.
- [ ] PR a `main` con checks verdes.
- [ ] Tag `vX.Y.Z` sobre el merge commit.
- [ ] Sync `main` → `develop` con `--no-ff`.
- [ ] Rama `hotfix/*` eliminada después del sync.
- [ ] Migración compatible hacia atrás, porque `develop` la recibe después.

## Después del release

- [ ] Verificación funcional del flujo crítico en producción.
- [ ] Incidentes o deuda detectada registrados como issue.
- [ ] Documentación e índice actualizados.
- [ ] Si algo falló, rollback ejecutado y post-mortem breve.
