"""Resolución de dependencias para los routers (solo HTTP ↔ core)."""

from __future__ import annotations

from fastapi import Request

from app.deps import Deps


def get_deps(request: Request) -> Deps:
    deps: Deps = request.app.state.deps
    return deps
