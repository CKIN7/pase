# Checklist de release y hotfix

> Usar antes de cortar un release o un hotfix.

## Antes del release

- [ ] `main` verde en CI.
- [ ] No hay PRs abiertos que deban entrar.
- [ ] Versión semver coherente entre `pyproject.toml`, `web/package.json` y
      `packages/contract/package.json`.
- [ ] `poe eval` sin regresión; tabla comparativa adjunta.
- [ ] Ninguna puerta en rojo: `citation_validity`, `false_availability`,
      `unsupported_claims`.
- [ ] Migraciones probadas desde cero y sobre datos existentes.
- [ ] Rollback definido: tag e imagen anterior identificados.
- [ ] Backups recientes de PostgreSQL y volumen de Qdrant.
- [ ] Coste estimado del release dentro de presupuesto (cambio de modelo o de corpus).

## PR de release

- [ ] Resumen de cambios y de métricas.
- [ ] Checks `lint`, `test`, `web` y `eval` verdes.
- [ ] Merge con la estrategia que corresponda (squash o merge commit).

## Tag y publicación

- [ ] Tag anotado `vX.Y.Z` sobre `main`.
- [ ] Se pushea solo ese tag (`git push origin vX.Y.Z`), no `--tags`.
- [ ] Imagen publicada como `sha-<full>` y `X.Y.Z`.
- [ ] `packages/contract` versionado si cambió el contrato del widget.

## Deploy

- [ ] Environment `production` aprobado.
- [ ] Pull de la imagen con tag inmutable.
- [ ] Migraciones one-shot aplicadas.
- [ ] `up -d --remove-orphans` completado.
- [ ] `GET /health/ready` responde 200 o `degraded` justificado.
- [ ] Smoke: una consulta con cita y una reserva hasta enlace de Calendly.
- [ ] Logs sin errores nuevos durante los primeros minutos.
- [ ] Métricas de latencia, error y coste estables.

## Hotfix

- [ ] Rama desde el tag en producción, no desde `main` con cambios pendientes.
- [ ] Bump de parche en commit aparte, al final.
- [ ] PR a `main` con checks verdes.
- [ ] Tag `vX.Y.(Z+1)` sobre el merge.
- [ ] Migración compatible hacia atrás.
- [ ] Rama `hotfix/*` eliminada.

## Después del release

- [ ] Verificación funcional del flujo crítico en producción.
- [ ] Fallos encontrados convertidos en casos de `eval/dataset.jsonl`.
- [ ] Documentación y `baseline.json` actualizados.
- [ ] Si algo falló: rollback ejecutado y post-mortem breve sin culpables.
