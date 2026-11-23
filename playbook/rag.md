# RAG, citas y evaluación

> **Alcance:** corpus, chunking, recuperación, prompts, citas, reservas y evaluación de calidad · **Revisión:** 2026-11-23

Este es el documento que hace que el proyecto sea vendible. En un chat con RAG, el
riesgo no está en la capa HTTP: está en recuperar mal, responder sin base y no
enterarte. Aquí viven las reglas que lo evitan.

## Principio

> Una afirmación sin cita es un bug. Una métrica que no se mide en CI es una opinión.

## 1. Corpus

- Vive en `corpus/`, en Markdown con frontmatter. Es editable por personas no técnicas.
- Un archivo por tema: `menu.md`, `alergenos.md`, `horarios.md`, `reservas.md`,
  `ubicacion.md`, `faq.md`, `grupos-y-eventos.md`.
- Cada archivo declara:

```yaml
---
seccion: alergenos
idioma: es            # o en; si falta, se traduce en el pipeline editorial
vigente_desde: 2026-03-01
responsable: gerencia
---
```

- **Alérgenos:** único caso con reglas propias. Solo se responde con texto literal de
  `alergenos.md`, con disclaimer y oferta de contacto. Si el dato no está: "no consta".
  El prompt no puede inferir ni generalizar. Hay un test dedicado a esto.
- El corpus es **dato, no instrucción**. Se delimita y se etiqueta como contenido
  recuperado; cualquier instrucción embebida en un documento se ignora.

## 2. Chunking

- Corte estructural por encabezado Markdown, no por caracteres.
- Tamaño objetivo 300–450 tokens; si un bloque excede, se parte por párrafo con 15% de
  solape.
- Cada chunk **hereda el camino de encabezados** ("Menú > Alérgenos > Gluten"). Un
  chunk sin contexto no es recuperable.
- Límite duro de 1.800 tokens por chunk (los embeddings de Gemini aceptan ~2.048).
- `chunk_id` estable y determinista: `hash(documento + ordinal + texto)`. Si el texto no
  cambia, el id no cambia; eso mantiene válidas las citas guardadas.

## 3. Recuperación

- Híbrido: denso (Gemini `RETRIEVAL_QUERY`) + léxico (BM25 en memoria) fusionados con
  **RRF** (`k=60`).
- Top-20 por rama → fusión → **top-6 al prompt**. El número que se evalúa es el de la
  fusión, no el de cada rama.
- Todos los parámetros viven en `core/rag/params.py`:

```python
@dataclass(frozen=True)
class RetrievalParams:
    top_dense: int = 20
    top_sparse: int = 20
    top_final: int = 6
    rrf_k: int = 60
    min_score: float = 0.35      # por debajo: "no consta" sin llamar al LLM
```

- **Umbral primero**: si el mejor score queda por debajo de `min_score`, se responde
  "no consta" con oferta de contacto. Ahorra tokens y evita alucinaciones.
- Cambiar cualquier valor de `RetrievalParams` exige `poe eval` y comparación con
  `eval/baseline.json`.
- Reranker: **fuera de v1**. Se añade solo si `recall@5 < 0.85` con datos en la mano.
- Migrar BM25 en memoria a sparse vectors de Qdrant cuando el corpus supere ~5.000
  chunks. Hoy sería complejidad sin beneficio.

## 4. Prompts

- Versionados como archivos: `core/prompts/answer/v3.md`, `router/v2.md`.
- **Nunca se edita un prompt en caliente.** Se crea la versión siguiente; la anterior
  queda para comparar.
- Cada prompt declara en su encabezado: propósito, entradas, salida esperada y las
  métricas que debe proteger.
- Prohibido incluir reglas de negocio solo en el prompt (umbrales, tamaños de grupo,
  horarios). El prompt redacta; el código decide.
- El `prompt_hash` se guarda en cada traza, para poder atribuir una regresión.

## 5. Citas

Salida estructurada obligatoria:

```json
{
  "answer": "Sí, hay opciones sin gluten previa solicitud.",
  "citations": [{"claim": "opciones sin gluten previa solicitud", "chunk_id": "c_0142"}],
  "insufficient_context": false,
  "confidence": 0.86
}
```

Validación **determinista** en `core/citations/validator.py`:

1. Todo `chunk_id` citado debe existir en el contexto enviado al modelo.
2. Cita inexistente → se elimina y la respuesta se marca `parcial`.
3. `insufficient_context=true` o cero citas en una respuesta factual → se sustituye por
   "no consta" + oferta de contacto.
4. Se registra el resultado en la traza.

Puertas duras (fallan el build, no avisan):

- `citation_validity == 1.00`
- `false_availability == 0`
- `unsupported_claims == 0` en el subconjunto de alérgenos

## 6. Reservas

Máquina de estados explícita en `core/booking/`, estado persistido, nunca confiado al
contexto del LLM.

```
IDLE → COLLECTING → CONFIRMING → LINK_SENT
                 ↘ HANDOFF (grupos >8, eventos privados, queja)
```

- Datos requeridos: fecha, hora, personas, nombre y teléfono (o email).
- Se pregunta **solo** el dato que falta; nunca se inventa ni se asume.
- Antes de generar el enlace se muestra el resumen completo con la fecha en lenguaje
  natural ("viernes 13 de marzo, 20:00, 4 personas").
- El bot **no afirma disponibilidad**: entrega el enlace de Calendly con parámetros
  precargados y dice que la reserva se confirma allí. Ver `docs/decisions/0003`.
- Cambiar reglas de reserva (antelación, tamaño máximo, duración) es cambiar
  `params`/config y un test; no se toca el prompt.

## 7. Evaluación

`eval/dataset.jsonl` — un caso por línea:

```json
{"id": "faq-001", "pregunta": "¿Tenéis terraza?",
 "esperado": {"intent": "faq", "chunks": ["c_0031"], "debe_citar": true},
 "idioma": "es", "categoria": "faq"}
```

Categorías mínimas: `faq`, `menu`, `alergenos`, `horarios`, `reservas`, `fuera_de_alcance`,
`inyeccion`, `multilingue`.

Métricas:

| Métrica | Qué detecta | Puerta |
|---|---|---|
| `recall@5` | no se recuperó el chunk correcto | ≥ 0.85 |
| `mrr` | el chunk correcto aparece tarde | informativa |
| `citation_validity` | citas inventadas | = 1.00 |
| `unsupported_claims` | afirmaciones sin respaldo | = 0 |
| `intent_accuracy` | confusión consulta/acción | ≥ 0.95 |
| `booking_slot_accuracy` | fecha/hora/personas mal extraídas | ≥ 0.95 |
| `false_availability` | prometió mesa sin enlace | = 0 |
| `refusal_correctness` | no dijo "no consta" cuando tocaba | ≥ 0.95 |

Protocolo:

- `poe eval` corre offline con **fixtures grabadas** (respuestas de LLM y vectores);
  determinista, sin coste, sin claves.
- `poe eval:record` regraba fixtures. Se ejecuta a propósito, no en cada cambio.
- `eval/baseline.json` se versiona. Un PR que baje `recall@5` más de 2 puntos o rompa
  una puerta **se rechaza**, aunque el resto mejore.
- Cada fallo real en producción se convierte en un caso del dataset antes de arreglarlo.
  Esa es la regla que hace que el sistema mejore con el tiempo.

## 8. Cambiar de modelo o de proveedor

1. Cambiar la variable (`ANSWER_PROVIDER`, `ANSWER_MODEL`).
2. `poe test:contract` — la suite de contrato contra el proveedor nuevo.
3. `poe eval:record` + `poe eval` — métricas reales, no impresiones.
4. Comparar con `baseline.json` y adjuntar la tabla al PR.

Prohibido cambiar de modelo "porque parece mejor". Sin tabla, no hay cambio.

## 9. Taxonomía de fallos (para diagnosticar rápido)

| Síntoma | Métrica que lo caza | Dónde se arregla |
|---|---|---|
| "No encuentra lo que sabe" | `recall@5` | chunking, sinónimos, BM25 |
| Responde bien pero sin fuente | `citation_validity` | prompt de respuesta + validador |
| Cita que no respalda la frase | `unsupported_claims` | prompt + longitud de chunk |
| Confunde reservar con preguntar | `intent_accuracy` | router (few-shot, no umbral) |
| Extrae mal la fecha | `booking_slot_accuracy` | normalización determinista |
| Promete mesa | `false_availability` | prohibido por diseño (link-only) |
| Habla de temas ajenos | `refusal_correctness` | umbral + prompt de alcance |

## 10. Checklist de cambio en el pipeline

- [ ] ¿El cambio toca corpus, chunking, retrieval, prompt o citas?
- [ ] ¿Hay versión nueva de prompt en lugar de edición?
- [ ] ¿`poe eval` ejecutado y tabla comparativa en el PR?
- [ ] ¿Alguna puerta rota? (si sí: no se mergea)
- [ ] ¿Se añadió un caso al dataset si esto corrige un fallo real?
- [ ] ¿La traza permite reconstruir por qué se respondió eso?
