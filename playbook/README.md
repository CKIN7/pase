# Engineering Playbook — Pase

> **Adaptado desde** `engineering-playbook-kit/` (referencia upstream, no editar).
> **Revisión:** 2026-11-23 · **Stack:** Python 3.12 + FastAPI · Vite + React · Qdrant · Gemini

Proceso y reglas del proyecto. Autocontenido: cada documento se lee solo cuando hace
falta. Las skills de `.agents/skills/` son resúmenes accionables que apuntan aquí.

## Capas

| Documento | Se consulta cuando... |
|---|---|
| [`phases.md`](./phases.md) | se planifica una fase, se abre un PR o se cierra un hito |
| [`architecture.md`](./architecture.md) | se añade capa, endpoint, caso de uso, migración o test |
| [`rag.md`](./rag.md) | se toca corpus, chunking, retrieval, prompts, citas o evaluación |
| [`contributing.md`](./contributing.md) | se crean ramas, commits, PRs, releases o hotfixes |
| [`devops.md`](./devops.md) | se toca CI, Docker, deploy, secretos o migraciones |
| [`checklists/pull-request.md`](./checklists/pull-request.md) | antes de abrir o mergear un PR |
| [`checklists/release.md`](./checklists/release.md) | antes de cortar un release o hotfix |
| [`_template-adr.md`](./_template-adr.md) | se registra una decisión en `docs/decisions/` |

## Skills

En `.agents/skills/` (resumen corto, enlaza al documento base):

| Skill | Documento base |
|---|---|
| `architecture` | `playbook/architecture.md` |
| `rag` | `playbook/rag.md` |
| `contributing` | `playbook/contributing.md` |
| `devops` | `playbook/devops.md` |

**Mantenimiento:** la documentación manda; la skill es el índice. Se actualiza primero
el documento y después el resumen. Nunca duplicar párrafos completos.

## Diferencias deliberadas respecto del kit original

El kit es genérico y asume un servicio HTTP con `develop` y despliegue continuo. Aquí
se cambian cinco cosas a propósito:

| Cambio | Motivo |
|---|---|
| Sin rama `develop`; trunk-based | equipo de una persona: `develop` añade ceremonia sin aislar riesgo |
| Commits por cambio lógico, no por archivo | un commit atómico puede tocar varios archivos y seguir compilando |
| Squash permitido en PR de feature | `main` legible: un PR = un commit; releases sí usan merge commit |
| `uv run poe` como runner único | no hay `make`/`just` en Windows; un solo punto de entrada |
| `rag.md` como documento de primer nivel | en este proyecto la calidad está en recuperación y prompts, no en capas HTTP |
| Job de evaluación en CI con fixtures grabadas | medir sin coste ni claves, y bloquear regresiones |

## Lo que se conserva del kit

- Dependencias hacia adentro y un único composition root.
- Validación en el borde y errores centralizados.
- Migraciones compatibles hacia atrás.
- Un artefacto inmutable por release y rollback probado.
- Healthchecks de liveness y readiness separados del rate limiter.
- Conventional Commits, commits atómicos y no reescribir historia publicada.

## Cómo se añade un documento

1. Crear el archivo en `playbook/` con el bloque "Cuándo se usa".
2. Añadirlo a la tabla de capas de este README.
3. Crear o actualizar la skill correspondiente en `.agents/skills/`.
4. Enlazarlo desde `AGENTS.md` si cambia el flujo de trabajo.
