"""PR 5: rate limit, RGPD (retención + /privacy) y transparencia IA (100% offline).

Reglas que prueban (playbook):
- El servicio público tiene un límite por IP honesto: 429 con
  Retry-After, no silencio.
- Las trazas de conversación no viven para siempre: retención
  aplicada en arranque, purge verificada.
- La transparencia IA es obligatoria en web y widget (texto visible).
"""

from __future__ import annotations

import asyncio
import time
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect

from app.api.ratelimit import RateLimiter
from app.bootstrap import build_deps, create_app
from app.config import Settings
from app.core.ports.trace import TurnTrace
from app.providers.relational_store import RelationalTraceSink


class TestRateLimiter:
    def test_ventana_deslizante_basica(self) -> None:
        limiter = RateLimiter(3)
        assert limiter.allow("ip1")
        assert limiter.allow("ip1")
        assert limiter.allow("ip1")
        assert not limiter.allow("ip1")
        assert limiter.allow("ip2")  # otro cliente, su propio hueco

    def test_ceros_desactivan(self) -> None:
        limiter = RateLimiter(0)
        for _ in range(100):
            assert limiter.allow("x")

    def test_ventana_reabre_hueco(self, monkeypatch: object) -> None:
        limiter = RateLimiter(2, window_s=0.05)
        limiter.allow("ip")
        limiter.allow("ip")
        assert not limiter.allow("ip")
        # monkeypatch del tiempo: ventana recientes se descartan
        orig = time.monotonic
        monkeypatch_setattr = getattr(monkeypatch, "setattr", None)
        if monkeypatch_setattr is not None:  # type: ignore[union-attr]
            monkeypatch_setattr(time, "monotonic", lambda: orig() + 0.2)  # type: ignore[union-attr]
        assert limiter.allow("ip")

    def test_429_en_el_router_con_retry_after(self) -> None:
        settings = Settings(
            _env_file=None,  # type: ignore[call-arg]
            env="test",
            answer_provider="echo",
            log_level="WARNING",
            rate_limit_per_minute=2,
        )
        app = create_app(settings=settings)
        with TestClient(app) as client:
            first = client.post(
                "/api/chat",
                json={"text": "hola", "locale": "es"},
                headers={"testclient_extra_ip": "ipA"},
            )
            second = client.post(
                "/api/chat",
                json={"text": "hola", "locale": "es"},
                headers={"testclient_extra_ip": "ipA"},
            )
            third = client.post(
                "/api/chat",
                json={"text": "hola", "locale": "es"},
                headers={"testclient_extra_ip": "ipA"},
            )
            assert first.status_code == 200
            assert second.status_code == 200
            assert third.status_code == 429
            assert third.headers.get("retry-after") is not None
            assert "rate_limited" in third.text
            # health y admin no están limitados
            assert client.get("/health").status_code == 200
            assert client.get("/api/traces").status_code == 200

    def test_rate_limit_cero_sin_middleware(self) -> None:
        settings = Settings(
            _env_file=None,  # type: ignore[call-arg]
            env="test",
            answer_provider="echo",
            log_level="WARNING",
            rate_limit_per_minute=0,
        )
        app = create_app(settings=settings)
        assert not any("RateLimitMiddleware" in str(m.cls) for m in app.user_middleware)


class TestRGPDRetencion:
    def test_purge_borra_solo_lo_vencido(self) -> None:
        sink = RelationalTraceSink(create_engine("sqlite://"), create_schema=True)

        def trace(trace_id: str, days_old: int) -> TurnTrace:
            return TurnTrace(
                trace_id=trace_id,
                message_id=f"m-{trace_id}",
                session_id="s1",
                tenant_id="demo",
                channel="web",
                locale="es",
                kind="rag",
                question="q",
                answer="a",
                below_threshold=False,
                created_at=datetime.now(UTC) - timedelta(days=days_old),
            )

        asyncio.run(sink.record(trace("vieja", 60)))
        asyncio.run(sink.record(trace("reciente", 1)))

        removed = sink.purge_older_than(retention_days=30)
        assert removed == 1
        assert sink.get_trace("vieja") is None
        assert sink.get_trace("reciente") is not None

    def test_arranque_aplica_retencion(self, tmp_path: object) -> None:
        db = str(tmp_path) + "/rgpd.db"  # type: ignore[operator]
        settings = Settings(
            _env_file=None,  # type: ignore[call-arg]
            env="test",
            answer_provider="echo",
            log_level="WARNING",
            trace_retention_days=1,
            database_url=f"sqlite:///{db}",
        )
        sink = RelationalTraceSink(create_engine(f"sqlite:///{db}"), create_schema=True)
        asyncio.run(
            sink.record(
                TurnTrace(
                    trace_id="antigua",
                    message_id="m",
                    session_id="s",
                    tenant_id="demo",
                    channel="web",
                    locale="es",
                    kind="rag",
                    question="q",
                    answer="a",
                    below_threshold=False,
                    created_at=datetime.now(UTC) - timedelta(days=10),
                )
            )
        )
        # el arranque purga antes de servir
        deps = build_deps(settings)
        app = create_app(settings=settings, deps=deps)
        with TestClient(app):
            inspector = inspect(create_engine(f"sqlite:///{db}"))
            tables = set(inspector.get_table_names())
            assert "turn_traces" in tables
        assert sink.get_trace("antigua") is None


class TestTransparenciaIA:
    def test_endpoint_privacy_documentado(self) -> None:
        settings = Settings(
            _env_file=None,  # type: ignore[call-arg]
            env="test",
            answer_provider="echo",
            log_level="WARNING",
            enable_traces=True,
            trace_retention_days=14,
        )
        app = create_app(settings=settings)
        with TestClient(app) as client:
            res = client.get("/health/privacy")
            assert res.status_code == 200
            body = res.json()
            assert "assistant" in body
            assert "IA" in body["assistant"]  # type: ignore[operator]
            conv = next(
                d
                for d in body["data_stored"]
                if "auditoría" in d["what"]  # type: ignore[operator]
            )
            assert conv["retention"] == "14 días"

    def test_privacy_sin_trazas_dice_verdad(self) -> None:
        settings = Settings(
            _env_file=None,  # type: ignore[call-arg]
            env="test",
            answer_provider="echo",
            log_level="WARNING",
            enable_traces=False,
        )
        app = create_app(settings=settings)
        with TestClient(app) as client:
            body = client.get("/health/privacy").json()
            conv = next(d for d in body["data_stored"] if "auditoría" in str(d["what"]))
            assert conv["retention"] == "no se guardan"
