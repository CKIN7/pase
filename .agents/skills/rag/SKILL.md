---
name: RAG
description: Reglas de corpus, chunking, recuperación híbrida, prompts versionados, citas verificables, reservas y evaluación con puertas de calidad. Úsala al tocar corpus, prompts, parámetros de retrieval, modelos, embeddings o el dataset de evaluación.
---

# RAG, citas y evaluación

Resumen accionable. **Fuente de verdad:** `playbook/rag.md`.

## Cuándo usarla

- Cambiar `corpus/`, chunking, `RetrievalParams`, prompts o modelo/embeddings.
- Tocar el validador de citas o la máquina de reservas.
- Añadir o ajustar casos de `eval/dataset.jsonl`.

## No negociable

- **Prompt nuevo = archivo nuevo** en `core/prompts/<tarea>/vN.md`. Nunca editar en
  caliente el que está en producción.
- **Ningún cambio de prompt, modelo, embeddings o retrieval se mergea sin `poe eval`**
  y sin tabla antes/después en el PR.
- Puertas duras: `citation_validity == 1.00`, `false_availability == 0`,
  `unsupported_claims == 0` (alérgenos), `recall@5 ≥ 0.85`, `intent_accuracy ≥ 0.95`.
- Regresión de más de 2 puntos en `recall@5` frente a `eval/baseline.json` bloquea.
- El bot **nunca afirma disponibilidad**: entrega enlace de Calendly (ADR 0003).
- Alérgenos: solo texto literal de `corpus/alergenos.md`, con disclaimer, sin inferir.
- Si el mejor score < `min_score`, se responde "no consta" sin llamar al LLM.
- Parámetros de retrieval en `core/rag/params.py`, no dispersos ni en `.env`.
- Chunking por encabezado Markdown con breadcrumb heredado; 300–450 tokens, 15% solape.
- Cambiar modelo de embeddings obliga a colección nueva (`chunks_<tenant>_<modelo>_<dim>`
  y reindexado.

## Flujo al cambiar el pipeline

1. ¿Toca corpus, chunking, retrieval, prompt o citas?
2. Crear versión nueva de prompt si aplica.
3. `uv run poe eval` y comparar con baseline.
4. Si corrige un fallo real, añadir el caso al dataset.
5. Adjuntar tabla de métricas al PR.

## Taxonomía de fallos

| Síntoma | Métrica | Dónde se arregla |
|---|---|---|
| No encuentra lo que sabe | `recall@5` | chunking, BM25, sinónimos |
| Responde sin fuente | `citation_validity` | prompt + validador |
| Cita no respalda la frase | `unsupported_claims` | prompt, tamaño de chunk |
| Confunde reservar con preguntar | `intent_accuracy` | router |
| Fecha mal extraída | `booking_slot_accuracy` | normalización determinista |
| Promete mesa | `false_availability` | link-only |

## Verificación

```bash
uv run poe eval
uv run poe test:contract     # solo si cambió el proveedor
```
