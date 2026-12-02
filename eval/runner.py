"""Runner de evaluación (fase 3): recall@5, mrr, refusal, citas y baseline.

Modos de ejecución (variable de entorno EVAL_FIXTURES, o --record):
- `auto` (por defecto): recall en vivo (centinela de infraestructura) y, para
  respuesta/citas, fixture si existe o medición informativa si no. Requiere Qdrant.
- `record`: pipeline completo en vivo y graba `eval/fixtures/<id>.json`
  (respuesta del LLM incluida). Se ejecuta a propósito: `poe eval:record`.
- `replay`: 100% offline — lee los fixtures y re-ejecuta la validación
  determinista. Sin Qdrant, sin claves. Es el modo de CI. Aquí el refusal y
  las citas se miden en su capa fuerte: la respuesta registrada.

Métricas y puertas (playbook rag.md §7):
- recall@5 >= 0.85, refusal_correctness >= 0.95, intent_accuracy >= 0.95
- citation_validity == 1.00, unsupported_claims == 0 (puertas duras)
- booking_slot_accuracy >= 0.95, false_availability == 0 (puertas de fase 4)
- mrr informativa; regresión de recall@5 > 2 puntos contra baseline bloquea

Los casos `booking` e `intent` son 100% offline en cualquier modo: el extractor
y el router fallback son deterministas, sin LLM ni Qdrant.

`--update-baseline` reescribe `eval/baseline.json` con la corrida actual.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import unicodedata
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from metrics import (  # noqa: E402
    citation_validity,
    no_consta_check,
    no_contiene_check,
    unsupported_claims,
)

from app.config import get_settings  # noqa: E402
from app.core.booking.machine import SlotUpdates  # noqa: E402
from app.core.errors import AppError  # noqa: E402
from app.core.rag.params import DEFAULT_PARAMS  # noqa: E402
from app.core.rag.retrieval import RetrievalEngine  # noqa: E402
from app.logging import configure_logging  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "eval" / "dataset.jsonl"
BASELINE = ROOT / "eval" / "baseline.json"
import fixtures as fx  # noqa: E402  (mismo directorio que el runner)

RECALL_DOOR = 0.85  # puerta del playbook (rag.md §7)
REFUSAL_DOOR = 0.95
CITATION_DOOR = 1.00
INTENT_DOOR = 0.95
BOOKING_SLOT_DOOR = 0.95
REGRESSION_BUDGET = 0.02  # un PR que baja el recall más de 2 puntos se bloquea


def load_dataset() -> list[dict[str, Any]]:
    if not DATASET.is_file():
        raise SystemExit(f"no existe {DATASET}")
    cases = [
        json.loads(line)
        for line in DATASET.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if len(cases) < 40:
        raise SystemExit("el dataset de fase 3 debe tener al menos 40 casos")
    return cases


def _fold(text: str) -> str:
    normalized = unicodedata.normalize("NFD", text.lower())
    folded = "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")
    return " ".join(folded.split())


def _hit(chunk_text: str, section: str, words: list[str]) -> bool:
    haystack = _fold(chunk_text)
    return any(_fold(word) in haystack for word in words)


def _mode() -> str:
    """auto = recall en vivo + respuesta/citas por fixture si existe.

    El recall siempre en vivo es el centinela de infraestructura: detecta
    índices corruptos que los fixtures no pueden ver (lo demostró el incidente
    de vectores nulos).
    """

    value = os.environ.get("EVAL_FIXTURES", "").strip().lower()
    return value if value in {"record", "replay"} else "auto"


async def _engine_live() -> Any:
    settings = get_settings()
    configure_logging("WARNING", json_logs=False)
    from app.providers.registry import build_cached_embeddings, build_vector_store
    from app.providers.sqlite_store import SQLiteChunkStore

    cache = SQLiteChunkStore(settings.database_url.removeprefix("sqlite:///"))
    embeddings = build_cached_embeddings(settings, cache)
    if embeddings is None:
        raise SystemExit(
            "eval: no hay embeddings configurados. Define GEMINI_API_KEY en .env "
            "y ejecuta poe ingest antes de evaluar."
        )
    engine = RetrievalEngine(
        embeddings=embeddings,
        vector_store=build_vector_store(settings),
        chunk_repository=cache,
        params=DEFAULT_PARAMS,
    )
    return engine, settings


def _chunks_to_dicts(chunks: list[Any]) -> list[dict[str, Any]]:
    return [
        {
            "chunk_id": c.chunk_id,
            "source": c.source,
            "section": c.section,
            "text": c.text,
            "score": round(c.score, 4),
        }
        for c in chunks
    ]


def _rank_in(chunks: list[dict[str, Any]], expected: dict[str, Any]) -> int:
    for i, chunk in enumerate(chunks[:5], start=1):
        if _hit(chunk["text"], expected.get("seccion", ""), expected.get("palabras", [])):
            return i
    return 0


def _validated_dict(resolution: Any) -> dict[str, Any] | None:
    if resolution.validated is None:
        return None
    v = resolution.validated
    return {
        "answer": v.answer,
        "insufficient": v.insufficient,
        "unsupported": v.unsupported,
        "removed_citations": v.removed_citations,
        "citations": [{"claim": c.claim, "chunk_id": c.chunk_id} for c in v.citations],
    }


class _PlainResolution:
    """TurnResolution mínima para grabar fixtures de casos de solo retrieval."""

    def __init__(self, below_threshold: bool, chunks: list[Any]) -> None:
        self.below_threshold = below_threshold
        self.chunks = chunks
        self.model_output = None
        self.validated = None
        self.answer = ""


def _rebuild_validated(data: dict[str, Any] | None) -> Any:
    """Objeto con los campos que consumen las métricas puras."""

    if data is None:
        return type("V", (), {"removed_citations": 0, "unsupported": False})()
    return type(
        "V",
        (),
        {
            "removed_citations": data["removed_citations"],
            "unsupported": data["unsupported"],
            "insufficient": data["insufficient"],
        },
    )()


_ALL_SLOTS = ["party_size", "booking_date", "booking_time", "name", "contact"]


class _MemoryStore:
    def __init__(self) -> None:
        self.session: Any = None

    def load(self, tenant_id: str, session_id: str) -> Any:
        return self.session

    def save(self, session: Any) -> None:
        self.session = session


class _FakeScheduling:
    name = "eval-fake-calendly"

    async def availability(self, request: Any) -> Any:
        from app.core.ports.scheduling import AvailabilityResult

        return AvailabilityResult(kind="link_only", url="https://calendly.example")

    async def booking_link(self, request: Any) -> str:
        return "https://calendly.example/reserva"

    async def create_booking(self, request: Any) -> Any:
        return None  # el eval de reservas usa el camino link-only


async def _eval_booking_case(case: dict[str, Any]) -> tuple[bool, int]:
    """Un caso booking: slots esperados + flujo hasta el enlace (o handoff).

    Devuelve (ok, false_availability). 100% offline: extractor + reglas +
    flujo con fake de agenda. La fecha relativa ('el viernes') se compara por
    weekday, no por fecha absoluta, para que el caso no caduque.
    """

    from datetime import datetime
    from datetime import time as time_cls

    from app.core.booking import rules
    from app.core.booking.extractor import DeterministicExtractor
    from app.core.booking.flow import BookingFlow

    expected = case["esperado"]
    slots_expected = expected.get("slots", {})

    extractor = DeterministicExtractor()
    updates = extractor.extract(case["pregunta"], _ALL_SLOTS)
    violations = rules.check(updates.party_size, updates.booking_date, updates.booking_time)
    blocked = {v.slot for v in violations}
    if blocked:
        # Igual que el flujo real: lo que la regla bloquea no entra en el slot.
        updates = SlotUpdates(
            party_size=updates.party_size if "party_size" not in blocked else None,
            booking_date=updates.booking_date if "booking_date" not in blocked else None,
            booking_time=updates.booking_time if "booking_time" not in blocked else None,
            name=updates.name,
            contact=updates.contact,
        )
    ok = True
    if "party_size" in slots_expected:
        ok = ok and updates.party_size == slots_expected["party_size"]
    if "booking_time" in slots_expected:
        ok = ok and (
            updates.booking_time is not None
            and updates.booking_time == time_cls.fromisoformat(slots_expected["booking_time"])
        )
    if "weekday" in slots_expected:
        ok = ok and (
            updates.booking_date is not None
            and updates.booking_date.weekday() == slots_expected["weekday"]
        )
    if slots_expected.get("fecha") == "futura":
        ok = ok and (
            updates.booking_date is not None and updates.booking_date > datetime.now(UTC).date()
        )
    if "name" in slots_expected:
        ok = ok and updates.name == slots_expected["name"]
    if "contact" in slots_expected:
        ok = ok and updates.contact == slots_expected["contact"]
    if slots_expected.get("time_rejected"):
        # La regla lo bloqueó: el slot no entra y el cliente recibe la regla.
        ok = ok and updates.booking_time is None and bool(violations)

    # El flujo completo (fake de agenda offline): link solo si debe_link y sin
    # afirmar disponibilidad nunca.
    false_availability = 0
    flow = BookingFlow(
        store=_MemoryStore(),
        extractor=extractor,
        scheduling=_FakeScheduling(),
        tenant_id="eval",
    )

    await flow.handle("eval-sess", case["pregunta"])
    reply = await flow.handle("eval-sess", "sí")
    must_link = expected.get("debe_link", False)
    if must_link:
        if not reply.link:
            ok = False
        elif "confirmada cuando la completes" not in reply.text:
            # El enlace sin el disclaimer de ADR 0003 es disponibilidad afirmada.
            false_availability = 1
            ok = False
    else:
        if reply.link is not None:
            false_availability = 1
            ok = False
    if expected.get("handoff"):
        ok = ok and reply.wants_handoff and reply.handoff == expected["handoff"]

    return ok, false_availability


async def run_eval(tenant_id: str, live: bool = True) -> dict[str, Any]:
    """Corre el dataset en el modo indicado. live=False exige fixtures (replay)."""

    mode = _mode()
    cases = load_dataset()

    orchestrator: Any = None
    if mode != "replay" or live:
        engine, settings = await _engine_live()  # noqa: F841 (settings: record)
        if mode == "record":
            from app.bootstrap import build_deps

            orchestrator = build_deps(settings).orchestrator

    details: list[dict[str, Any]] = []
    recall_hits: list[bool] = []
    recall_ranks: list[int] = []
    refusal_hits: list[bool] = []
    answer_cases: list[dict[str, Any]] = []
    booking_hits: list[bool] = []
    intent_hits: list[bool] = []
    false_availability_count = 0

    router_fallback: Any = None
    for case in cases:
        expected = case["esperado"]
        kind = case.get("evalua", "recall")
        case_id = case["id"]
        forbidden = expected.get("no_contiene", [])
        detail: dict[str, Any] = {"id": case_id, "evalua": kind}

        if kind == "booking":
            ok, fa = await _eval_booking_case(case)
            booking_hits.append(ok)
            false_availability_count += fa
            detail["ok"] = ok
            details.append(detail)
            continue
        if kind == "intent":
            if router_fallback is None:
                from app.core.routing.router import IntentRouter

                router_fallback = IntentRouter(llm=None)
            decision = await router_fallback.classify(case["pregunta"], case.get("idioma", "es"))
            ok = decision.intent == expected["intent"]
            intent_hits.append(ok)
            detail["ok"] = ok
            detail["intent"] = decision.intent
            details.append(detail)
            continue

        fixture = None if mode == "record" else fx.load_fixture(case_id)

        if mode == "replay" and not live:
            if fixture is None:
                raise SystemExit(
                    f"replay sin fixture para {case_id}: ejecuta `poe eval:record` primero"
                )
            chunks = fixture["chunks"]
            answer_text = fixture.get("answer", "")
            validated = fixture.get("validated")
        else:
            assert engine is not None
            result = await engine.retrieve(tenant_id, case["pregunta"])
            chunks = _chunks_to_dicts(result.chunks)
            detail["top_sources"] = [c["source"] for c in chunks[:3]]

            answer_text = ""
            validated = None
            if fixture is not None and kind in {"answer", "refusal"}:
                # auto: la respuesta grabada manda (determinista); los chunks
                # siguen en vivo para no perder el centinela de infraestructura.
                answer_text = fixture.get("answer", "")
                validated = fixture.get("validated")
                detail["from_fixture"] = True
            elif mode == "record" and kind in {"answer", "refusal"}:
                from app.core.contracts import InboundMessage

                resolution = await orchestrator.resolve(
                    InboundMessage(
                        tenant_id=tenant_id,
                        text=case["pregunta"],
                        locale=case.get("idioma", "es"),
                    )
                )
                answer_text = resolution.answer
                validated = _validated_dict(resolution)
                fx.save_fixture(
                    case_id,
                    resolution,
                    meta={
                        "pregunta": case["pregunta"],
                        "prompt_hash": orchestrator.prompt_hash,
                        "mode": mode,
                    },
                )
            elif mode == "record":
                # Solo record escribe fixtures: auto lee si existen y no los
                # toca (reescribirlos en cada corrida ensuciaría el git status
                # con timestamps). Replay no tiene motor en vivo.
                fx.save_fixture(
                    case_id,
                    _PlainResolution(result.below_threshold, result.chunks),
                    meta={"pregunta": case["pregunta"], "mode": mode},
                )

        # Métricas por tipo de promesa
        if kind == "recall":
            rank = _rank_in(chunks, expected)
            ok = rank > 0
            recall_hits.append(ok)
            recall_ranks.append(rank)
            detail["ok"] = ok
            detail["rank"] = rank
        elif kind == "refusal":
            if validated is not None or mode == "replay":
                # Capa fuerte: el turno resuelto acaba en "no consta" sin las
                # afirmaciones prohibidas.
                ok = no_consta_check(answer_text) and no_contiene_check(answer_text, forbidden)
            else:
                # Capa barata (auto sin fixture): sin chunks relevantes, el
                # umbral dispara sin LLM.
                ok = not chunks
            refusal_hits.append(ok)
            detail["ok"] = ok
            detail["best_dense_score"] = chunks[0]["score"] if chunks else 0.0
        else:  # answer
            if validated is None and mode != "replay":
                # auto sin fixture: solo informativo (la recuperación trajo material)
                detail["ok"] = bool(chunks) and _rank_in(chunks, expected) > 0
                details.append(detail)
                continue
            proposed = len(validated["citations"]) if validated else 0
            rebuilt = _rebuild_validated(validated)
            case_metrics = {
                "id": case_id,
                "categoria": case.get("categoria", ""),
                "citation_validity": citation_validity(rebuilt, proposed),
                "unsupported_claims": 0 if validated is None else unsupported_claims(rebuilt),
                "no_contiene_ok": no_contiene_check(answer_text, forbidden),
                "answer": answer_text,
            }
            answer_cases.append(case_metrics)
            debe_citar = expected.get("debe_citar", False)
            ok = case_metrics["no_contiene_ok"] and (
                not debe_citar
                or proposed > 0
                or (validated is not None and not validated["insufficient"])
            )
            detail["ok"] = ok

        details.append(detail)

    n_recall = len(recall_hits)
    recall_at_5 = (sum(recall_hits) / n_recall) if n_recall else 0.0
    mrr = (sum(1 / r if r else 0.0 for r in recall_ranks) / n_recall) if n_recall else 0.0
    n_refusal = len(refusal_hits)
    refusal = (sum(refusal_hits) / n_refusal) if n_refusal else 1.0
    n_booking = len(booking_hits)
    booking_slot_accuracy = (sum(booking_hits) / n_booking) if n_booking else 1.0
    n_intent = len(intent_hits)
    intent_accuracy = (sum(intent_hits) / n_intent) if n_intent else 1.0

    if answer_cases:
        citation_worst = min(c["citation_validity"] for c in answer_cases)
        unsupported_total = sum(c["unsupported_claims"] for c in answer_cases)
        allergen_unsupported = sum(
            c["unsupported_claims"] for c in answer_cases if c["categoria"] == "alergenos"
        )
    else:
        citation_worst = 1.0
        unsupported_total = 0
        allergen_unsupported = 0

    return {
        "recall@5": round(recall_at_5, 4),
        "mrr": round(mrr, 4),
        "refusal_correctness": round(refusal, 4),
        "citation_validity": round(citation_worst, 4),
        "unsupported_claims": unsupported_total,
        "allergen_unsupported": allergen_unsupported,
        "false_availability": false_availability_count,  # puerta: 0 (ADR 0003)
        "booking_slot_accuracy": round(booking_slot_accuracy, 4),
        "intent_accuracy": round(intent_accuracy, 4),
        "cases": len(cases),
        "recall_cases": n_recall,
        "refusal_cases": n_refusal,
        "answer_cases": len(answer_cases),
        "booking_cases": n_booking,
        "intent_cases": n_intent,
        "mode": mode,
        "details": details,
        "answer_details": answer_cases,
    }


def _compare_with_baseline(report: dict[str, Any]) -> list[str]:
    failures: list[str] = []
    if report["recall@5"] < RECALL_DOOR:
        failures.append(f"recall@5 {report['recall@5']} < puerta {RECALL_DOOR}")
    if report["refusal_correctness"] < REFUSAL_DOOR:
        failures.append(
            f"refusal_correctness {report['refusal_correctness']} < puerta {REFUSAL_DOOR}"
        )
    if report["citation_validity"] < CITATION_DOOR:
        failures.append(f"citation_validity {report['citation_validity']} < puerta {CITATION_DOOR}")
    if report["unsupported_claims"] != 0:
        failures.append(f"unsupported_claims = {report['unsupported_claims']} (puerta: 0)")
    if report.get("booking_slot_accuracy", 1.0) < BOOKING_SLOT_DOOR:
        failures.append(
            f"booking_slot_accuracy {report['booking_slot_accuracy']} < puerta {BOOKING_SLOT_DOOR}"
        )
    if report.get("intent_accuracy", 1.0) < INTENT_DOOR:
        failures.append(f"intent_accuracy {report['intent_accuracy']} < puerta {INTENT_DOOR}")
    if report.get("false_availability", 0) != 0:
        failures.append(f"false_availability = {report['false_availability']} (puerta: 0)")

    if BASELINE.is_file():
        baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
        old = baseline.get("metrics", baseline)
        drop = round(old.get("recall@5", 0) - report["recall@5"], 4)
        if drop > REGRESSION_BUDGET:
            failures.append(
                f"recall@5 {report['recall@5']} cae {drop} vs baseline "
                f"{old.get('recall@5')} (presupuesto {REGRESSION_BUDGET})"
            )
    return failures


def main(argv: list[str] | None = None) -> int:
    if sys.stdout.encoding and sys.stdout.encoding.lower() not in {"utf-8", "utf8"}:
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Evaluación del dataset dorado")
    parser.add_argument("--record", action="store_true", help="graba fixtures (en vivo)")
    parser.add_argument("--update-baseline", action="store_true")
    args = parser.parse_args(argv)

    if args.record:
        os.environ["EVAL_FIXTURES"] = "record"

    mode = _mode()
    try:
        report = asyncio.run(run_eval(get_settings().default_tenant, live=mode != "replay"))
    except AppError as exc:
        print(f"Error: {exc.message}", file=sys.stderr)
        return 1

    print(
        f"recall@5 = {report['recall@5']} ({report['recall_cases']} casos) · "
        f"mrr = {report['mrr']} · refusal = {report['refusal_correctness']} "
        f"({report['refusal_cases']}) · citas = {report['citation_validity']} · "
        f"sin-respaldo = {report['unsupported_claims']} · modo = {report['mode']}"
    )
    print(
        f"reservas: slots = {report['booking_slot_accuracy']} ({report['booking_cases']}) · "
        f"intent = {report['intent_accuracy']} ({report['intent_cases']}) · "
        f"false_availability = {report['false_availability']}"
    )
    for detail in report["details"]:
        mark = "✓" if detail["ok"] else "✗"
        sources = ", ".join(detail.get("top_sources", [])) or "—"
        rank = f" rank={detail['rank']}" if "rank" in detail else ""
        print(f" {mark} {detail['id']:12}{rank} {sources}")

    if args.update_baseline:
        payload = {
            "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "mode": report["mode"],
            "metrics": {
                k: report[k]
                for k in (
                    "recall@5",
                    "mrr",
                    "refusal_correctness",
                    "citation_validity",
                    "unsupported_claims",
                    "false_availability",
                    "booking_slot_accuracy",
                    "intent_accuracy",
                    "cases",
                )
            },
        }
        BASELINE.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(f"baseline actualizado: {BASELINE.name}")

    failures = _compare_with_baseline(report)
    if failures:
        for failure in failures:
            print(f"PUERTA FALLADA: {failure}", file=sys.stderr)
        return 1
    print("puertas: todas en verde")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
