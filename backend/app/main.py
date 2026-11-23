"""Punto de entrada para `uvicorn app.main:app`."""

from __future__ import annotations

from app.bootstrap import create_app

app = create_app()
