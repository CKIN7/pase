# 0002 - Puertos y adaptadores para LLM y embeddings

> **Estado:** Aceptada · **Fecha:** 2026-11-23 · **Decisores:** equipo del proyecto

## Contexto

Hoy se usa Gemini para embeddings y generación. Mañana puede ser OpenRouter, un modelo
local, o el proveedor que exija un cliente. El proyecto aspira a venderse, así que el
proveedor no puede estar incrustado en la lógica.

## Problema

¿Cómo permitir cambiar de proveedor de LLM o de embeddings sin tocar el núcleo, y sin
que el cambio degrade la calidad en silencio?

## Opciones consideradas

| Opción | Ventajas | Desventajas |
|---|---|---|
| Llamadas directas al SDK | rápido de escribir | acoplamiento total; cambiar = refactor |
| LiteLLM / LangChain | muchos proveedores gratis | dependencia grande; pierde control de `task_type` y del JSON Schema |
| Puertos + adaptadores propios | control total, 30 líneas por proveedor | hay que mantener los adaptadores |

## Decisión

Arquitectura hexagonal: `core/` depende de `Protocol` en `ports/`; `providers/` contiene
los adaptadores y `registry.py` resuelve por nombre desde configuración.

- Roles separados: `ROUTER_PROVIDER`, `ANSWER_PROVIDER`, `EMBEDDINGS_PROVIDER`,
  `SCHEDULING_PROVIDER`.
- Cada adaptador declara `capabilities` y el arranque falla si falta una capacidad
  requerida.
- Suite de contrato ejecutada contra todos los adaptadores.
- Un test prohíbe importar SDKs desde `core/`.
- Cambiar de modelo exige `poe eval` con tabla comparativa.

## Consecuencias

- **Positivas:** cambiar de LLM es una variable de entorno; añadir proveedor es un
  archivo + contrato en verde; la evaluación se convierte en comparador de modelos.
- **Negativas:** una capa de indirección y adaptadores que mantener.
- **Seguimiento:** si se llega a 5+ proveedores, reevaluar LiteLLM. Cambiar el modelo de
  embeddings obliga a reindexar (colección con modelo y dimensión en el nombre).

## Referencias

- `playbook/architecture.md` → Capas, Composition root
- `playbook/rag.md` → Cambiar de modelo o proveedor
