# Engineering Playbook

> **Tipo:** Kit portable · **Alcance:** contribución, DevOps y arquitectura · **Revisión:** 2026-11-15

Conjunto de prácticas de ingeniería reutilizables en cualquier proyecto. Es
autocontenido: no depende de `source/` ni del stack de este repositorio. Se puede
copiar tal cual a otro repo y adaptar solo los bloques marcados como **Contexto del
proyecto**.

## Para qué sirve

- Dejar por escrito cómo se contribuye, cómo se entrega y qué reglas de arquitectura
  se respetan.
- Servir de fuente de verdad para las skills de `.opencode/skills/`: el agente carga
  un resumen accionable y abre el documento completo solo cuando hace falta.
- Evitar que cada proyecto reinvente el mismo proceso y que el contexto del agente se
  llene con documentos enteros.

## Capas del kit

| Capa | Archivo | Se consulta cuando... |
|------|---------|-----------------------|
| Contribución | [`contributing.md`](./contributing.md) | se crean ramas, commits, PRs, releases o hotfixes |
| DevOps | [`devops.md`](./devops.md) | se toca CI, Docker, deploy, secretos, migraciones o rollback |
| Arquitectura | [`architecture.md`](./architecture.md) | se agregan features, capas, endpoints, colas o tests |
| Checklist de PR | [`checklists/pull-request.md`](./checklists/pull-request.md) | antes de abrir o mergear un PR |
| Checklist de release | [`checklists/release.md`](./checklists/release.md) | antes de cortar un release o un hotfix |
| Plantilla de ADR | [`_template-adr.md`](./_template-adr.md) | se registra una decisión de arquitectura |

## Skills

Las skills viven en `.opencode/skills/` y son deliberadamente cortas:

| Skill | ID | Documento base |
|-------|----|----------------|
| Contribución | `contributing` | `playbook/contributing.md` |
| DevOps | `devops` | `playbook/devops.md` |
| Arquitectura | `architecture` | `playbook/architecture.md` |

**Regla de mantenimiento:** la documentación es la fuente de verdad; la skill es el
índice accionable. Si cambia una regla, se actualiza primero el documento y después el
resumen de la skill. No duplicar párrafos completos: la skill enlaza secciones.

## Cómo adoptarlo en otro proyecto

1. Copiar `playbook/` y `.opencode/skills/` a la raíz del nuevo repositorio.
2. Reemplazar cada bloque **Contexto del proyecto** por los datos reales: runtime,
   gestor de paquetes, base de datos, ramas y comandos.
3. Ajustar los comandos de validación de `contributing.md`, `devops.md` y las skills.
4. Si el proyecto no usa `develop`, borrar esa parte del modelo de ramas y actualizar
   el diagrama, las tablas y las skills. El resto de las reglas sigue vigente.
5. Registrar las decisiones propias con `_template-adr.md` en `docs/decisions/`.
6. Agregar el playbook al `AGENTS.md` del proyecto como referencia, no como copia.

## Qué conservar aunque el stack cambie

- Merge commits, commits atómicos y prohibición de reescribir historia publicada.
- Un solo artefacto inmutable por release y rollback probado.
- Migraciones compatibles hacia atrás.
- Dependencias hacia adentro y un único composition root.
- Validación en el borde, errores centralizados y SQL parametrizado.
- Healthchecks de liveness y readiness separados del rate limiter.

## Convenciones de este kit

- Markdown, un tema por archivo, enlaces relativos.
- Sin secretos, hosts reales ni datos de usuarios en ejemplos.
- PowerShell como shell por defecto; se indica bash cuando el comando difiere.
- Los nombres de rama, tags y commits son ejemplos: manda la convención, no el ejemplo.
