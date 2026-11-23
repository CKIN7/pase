# 0001 - Stack: Python/FastAPI + Vite/React

> **Estado:** Aceptada · **Fecha:** 2026-11-23 · **Decisores:** equipo del proyecto

## Contexto

El proyecto combina RAG, evaluación de calidad, un front conversacional y un widget
embebible. La persona que lo desarrolla trabaja en Windows, con Docker, Node 24 y
Python 3.14 instalados. El objetivo es un producto vendible, no una demo.

## Problema

¿En qué lenguaje y frameworks se construye para maximizar velocidad de desarrollo sin
perder el ecosistema necesario para medir calidad?

## Opciones consideradas

| Opción | Ventajas | Desventajas |
|---|---|---|
| Node/TS full-stack | un solo lenguaje | ecosistema de evaluación y ML pobre; BM25 y tokenización inmaduros |
| Python + FastAPI | ecosistema RAG completo, async, Pydantic, SSE | dos lenguajes en el repo |
| Python + Next.js | front "moderno" | SSR y RSC sin uso real; dos toolchains distintos |
| Go / Rust | rendimiento | sin SDKs ni librerías de embeddings; iteración lenta |

## Decisión

- Backend: **Python 3.12** (no 3.14: las ruedas de torch y compañía van por detrás) con
  `uv`, **FastAPI**, Pydantic v2, SQLAlchemy + Alembic.
- Front: **Vite + React 19 + TypeScript**, SPA servida como estáticos.
- Widget: **Vite + Preact** en Shadow DOM, build independiente.
- Contrato compartido en `packages/contract`.

Descartado: Next.js (no aporta SSR a un chat), Streamlit (no vendible), LangChain
(oculta la lógica que es el diferencial).

## Consecuencias

- **Positivas:** evaluación y embeddings en su ecosistema nativo; el front se despliega
  como estáticos, sin runtime Node en producción; un proceso sirve API y web.
- **Negativas:** dos gestores de paquetes (`uv`, `pnpm`) y dos lenguajes.
- **Seguimiento:** si aparece la necesidad de SEO (landing comercial), se hará un
  proyecto Astro aparte que consuma la misma API.

## Referencias

- `playbook/architecture.md`, `AGENTS.md`
