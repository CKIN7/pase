## Qué cambia

<!-- Una frase. Si necesitas dos párrafos, quizá sea dos PRs. -->

## Por qué

<!-- El motivo, no el diff. Enlaza issue, ADR o fallo real. -->

Refs:

## Cómo probarlo

1.
2.

## Evaluación

<!-- Obligatorio si toca corpus/, core/prompts/, core/rag/params.py, modelo o embeddings. -->

| Métrica | Antes | Después |
|---|---|---|
| recall@5 | | |
| citation_validity | | |
| false_availability | | |
| intent_accuracy | | |

## Checklist

- [ ] Un solo tema; diff ≤400 líneas
- [ ] `uv run poe lint` en verde
- [ ] `uv run poe test` en verde
- [ ] `pnpm -C web build` (y `test`) si se tocó front
- [ ] `uv run poe eval` sin regresión (si aplica)
- [ ] Puertas en verde: `citation_validity`, `false_availability`, `unsupported_claims`
- [ ] `.env.example` actualizado si hay config nueva
- [ ] ADR en `docs/decisions/` si cambió una decisión
- [ ] Sin secretos, `data/` ni datos reales

## Notas de despliegue

<!-- Migraciones, flags, orden de deploy, coste estimado. "No aplica" si no hay. -->
