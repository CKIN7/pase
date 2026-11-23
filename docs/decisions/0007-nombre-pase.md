# 0007 - Nombre del producto: Pase

> **Estado:** Aceptada · **Fecha:** 2026-11-23 · **Decisores:** equipo del proyecto

## Contexto

El proyecto necesita un nombre para el repositorio, el paquete, el dominio, el widget y
la conversación comercial. Se elige ahora porque toca identificadores técnicos
(`pyproject`, prefijo del widget, slug del tenant) y renombrar más tarde tiene coste.

## Problema

¿Con qué nombre se identifica un producto que responde preguntas con fuentes
verificables y gestiona reservas, sin encasillarlo en un vertical ni en una tecnología?

## Opciones consideradas

| Opción | Ventajas | Desventajas |
|---|---|---|
| `asistente-restaurante` | descriptivo, sin ambigüedad | genérico, no es marca, encasilla el vertical |
| `Pase` | metáfora de control de calidad en cocina; corto; sin acento | término común, requiere posicionamiento |
| `Cita` | doble sentido: cita bibliográfica y cita como reserva | palabra común, imposible de proteger |
| `Maître` | el rol que gestiona reservas | acento; obliga a `maitre` en identificadores |
| `Comensal` | cálido, humano | no comunica verificación |
| `PaseRAG` | explicita la técnica | envejece con la tecnología |

## Decisión

**Pase.** El *pase* es el punto de la cocina donde el chef revisa cada plato antes de que
salga: es exactamente lo que hace el validador de citas y la puerta de disponibilidad.

Lema: **"lo que no está en la carta, no sale"**.

Fuera de alcance: no se añade sufijo tecnológico (`PaseRAG`, `PaseAI`), porque la técnica
es un detalle de implementación y el diferencial es la garantía de fuente.

Identificadores:

- Paquete Python: `pase`; módulo interno sigue siendo `app` (los imports no cambian).
- Paquete del front: `@pase/web`; global del widget: `window.Pase`.
- Colecciones Qdrant: `chunks_<tenant>_<modelo>_<dim>` (no llevan marca).
- Tenant de ejemplo: `demo`.

## Consecuencias

- **Positivas:** nombre corto, pronunciable en ES y EN, sin acentos en identificadores;
  escalable a otros verticales sin sonar fuera de lugar.
- **Negativas:** "pase" es una palabra común: el posicionamiento depende del lema y del
  contexto de uso, no del nombre.
- **Seguimiento:** verificar disponibilidad de dominio (`pase.app`, `pase.es`,
  `getpase.com`) y registro de marca en clases 9 y 42 antes de material comercial.

## Referencias

- `README.md`, `AGENTS.md`
- ADR 0001 (stack)
