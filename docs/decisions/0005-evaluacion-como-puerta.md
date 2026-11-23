# 0005 - Evaluación como puerta de calidad

> **Estado:** Aceptada · **Fecha:** 2026-11-23 · **Decisores:** equipo del proyecto

## Contexto

En un sistema RAG el modo de fallo típico es silencioso: el chat responde con seguridad
algo que no está en el corpus o cita una fuente que no respalda la frase. Un demo no lo
detecta; un cliente sí.

## Problema

¿Cómo se decide si un cambio de prompt, de modelo o de chunking mejora o empeora, sin
depender de impresiones y sin gastar tokens en cada PR?

## Opciones consideradas

| Opción | Ventajas | Desventajas |
|---|---|---|
| Revisión manual de respuestas | cero infraestructura | no escala, sesgada, no reproducible |
| RAGAS | métricas estándar | dependencias pesadas, acopla el runner |
| Métricas propias + dataset dorado + fixtures | control, determinismo, sin coste en CI | hay que construirlo |

## Decisión

- `eval/dataset.jsonl` con 40 casos y expectativa por caso.
- Métricas propias: `recall@5`, `mrr`, `citation_validity`, `unsupported_claims`,
  `intent_accuracy`, `booking_slot_accuracy`, `false_availability`,
  `refusal_correctness`.
- `eval/baseline.json` versionado; el runner falla si hay regresión de más de 2 puntos.
- **Puertas duras:** `citation_validity == 1.00`, `false_availability == 0`,
  `unsupported_claims == 0` en alérgenos.
- CI ejecuta con `EVAL_FIXTURES=replay` (respuestas y vectores grabados): determinista,
  sin claves y sin coste. Regrabar es un acto deliberado.
- La evaluación empieza en la fase 1 con 10 preguntas de recall y se formaliza en la 3.
- Todo fallo real en producción se convierte en caso del dataset antes de corregirse.

## Consecuencias

- **Positivas:** decisiones de modelo con tabla; regresiones bloqueadas; la evaluación
  sirve también como comparador entre proveedores.
- **Negativas:** mantener fixtures y dataset; el dataset se queda corto si no se alimenta
  con fallos reales.
- **Seguimiento:** revisar el dataset cada vez que se añade una sección al corpus.

## Referencias

- `playbook/rag.md` → Evaluación
- `playbook/devops.md` → Evaluación en CI sin gastar tokens
