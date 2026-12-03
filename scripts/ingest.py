"""CLI de ingesta: `uv run poe ingest [--force]`."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.config import get_settings  # noqa: E402
from app.core.errors import AppError  # noqa: E402
from app.core.rag.ingest import IngestService  # noqa: E402
from app.logging import configure_logging  # noqa: E402
from app.providers.database import build_chunk_store  # noqa: E402
from app.providers.registry import build_cached_embeddings, build_vector_store  # noqa: E402


async def main() -> int:
    parser = argparse.ArgumentParser(description="Reindexa corpus de un tenant")
    parser.add_argument("--force", action="store_true", help="reindexa aunque no cambie el hash")
    parser.add_argument(
        "--tenant",
        default=None,
        help="tenant del corpus (default: DEFAULT_TENANT). El corpus_root"
        " del tenant viene de TENANTS_JSON.",
    )
    args = parser.parse_args()

    settings = get_settings()
    configure_logging(settings.log_level, json_logs=settings.is_prod)

    cache = build_chunk_store(settings)
    embeddings = build_cached_embeddings(settings, cache)
    if embeddings is None:
        print(
            "No hay proveedor de embeddings configurado (¿falta GEMINI_API_KEY en .env?).",
            file=sys.stderr,
        )
        return 2

    if args.tenant is not None:
        from app.providers.tenant_registry import parse_tenants

        directory = parse_tenants(settings)
        if directory.get(args.tenant) is None:
            print(
                f"tenant desconocido: {args.tenant} (disponibles: {', '.join(sorted(directory))})",
                file=sys.stderr,
            )
            return 2
        corpus_root = Path(directory[args.tenant].corpus_root)
        tenant_id = args.tenant
    else:
        corpus_root = Path("corpus")
        tenant_id = settings.default_tenant

    service = IngestService(
        corpus_root=corpus_root,
        tenant_id=tenant_id,
        embeddings=embeddings,
        vector_store=build_vector_store(settings),
        chunk_store=cache,
    )
    try:
        report = await service.run(force=args.force)
    except AppError as exc:
        print(f"Error: {exc.message}", file=sys.stderr)
        return 1

    total = await service.count()
    print(report.summary())
    print(f"puntos en Qdrant: {total}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
