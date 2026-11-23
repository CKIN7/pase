# 0004 - Canales como adaptadores finos

> **Estado:** Aceptada · **Fecha:** 2026-11-23 · **Decisores:** equipo del proyecto

## Contexto

V1 entrega web propia y widget embebible. Email y WhatsApp están previstos. Los canales
difieren en transporte, formato, límites de longitud y capacidad de streaming, pero la
lógica de negocio (RAG, reservas, citas) es la misma.

## Problema

¿Dónde vive la lógica de canal para que añadir WhatsApp o email no obligue a tocar el
core?

## Opciones consideradas

| Opción | Ventajas | Desventajas |
|---|---|---|
| Lógica por canal (cada uno su chat) | simple al principio | duplicación; tres RAG distintos |
| Un controlador con `if channel ==` | un solo archivo | acopla el core a los canales; crece sin control |
| Contrato `InboundMessage`/`OutboundMessage` + adaptadores | añadir canal = una función | exige pensar el contrato antes |

## Decisión

El core expone eventos (`token`, `citations`, `action`, `handoff`) y trabaja solo con
`InboundMessage`/`OutboundMessage`. Cada canal traduce y decide si hace streaming o
acumula. `channels/{web,embed,email,whatsapp}` son adaptadores sin lógica de negocio.

El widget es un build Vite+Preact independiente del SPA de React, servido como
`widget.js` e incrustado en Shadow DOM con allowlist de dominios.

## Consecuencias

- **Positivas:** email y WhatsApp serán implementar una función de traducción; un canal
  lento (email) no contamina al rápido (web); el widget no arrastra el peso de la app.
- **Negativas:** el contrato de `OutboundMessage` es la API más estable del sistema y
  exige versionado cuando cambie.
- **Seguimiento:** si un canal necesita semántica propia (plantillas de WhatsApp), se
  resuelve en el adaptador, nunca en el core.

## Referencias

- `playbook/architecture.md` → Capas
- `docs/decisions/0001-stack.md`
