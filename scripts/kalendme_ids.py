"""Resuelve los KALENDME_USER_ID y KALENDME_LINK_ID para el .env.

Lee KALENDME_API_KEY del entorno o del .env local (sin imprimirla jamás) y
consulta la API v1: lista los usuarios de la organización y, por cada uno,
sus links. Con esto el usuario completa su .env sin buscar ids a mano.

Uso: uv run python scripts/kalendme_ids.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import httpx


def _load_env() -> None:
    """Carga .env a os.environ sin sobreescribir lo que ya esté."""

    env_file = Path(__file__).resolve().parents[1] / ".env"
    if not env_file.is_file():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"'))


def main() -> int:
    _load_env()
    api_key = os.environ.get("KALENDME_API_KEY", "")
    base = os.environ.get("KALENDME_BASE_URL", "https://www.kalendme.com").rstrip("/")
    if not api_key:
        print("ERROR: falta KALENDME_API_KEY (en el entorno o en .env)", file=sys.stderr)
        return 1

    headers = {"Authorization": f"Bearer {api_key}"}
    try:
        response = httpx.get(f"{base}/api/v1/users", headers=headers, timeout=15)
        response.raise_for_status()
        users = response.json()
        if isinstance(users, dict):  # algunas respuestas vienen paginadas
            users = users.get("users", users.get("data", []))
        for user in users:
            user_id = user.get("id")
            print(
                f"usuario: id={user_id} urlString={user.get('urlString')} name={user.get('name')}"
            )
            links_response = httpx.get(
                f"{base}/api/v1/users/{user_id}/links", headers=headers, timeout=15
            )
            links_response.raise_for_status()
            links = links_response.json()
            if isinstance(links, dict):
                links = links.get("links", links.get("data", []))
            for link in links:
                print(
                    f"    link: id={link.get('id')} urlString={link.get('urlString')} "
                    f"title={link.get('title')!r} duración={link.get('durationMinutes')}min"
                )
            print(
                f"\n  → para tu .env:  KALENDME_USER_ID={user_id}"
                f"  KALENDME_LINK_ID=<el id del link 'Reserva de mesa'>"
            )
        return 0
    except httpx.HTTPStatusError as exc:
        print(f"ERROR HTTP {exc.response.status_code}: {exc.response.text[:300]}", file=sys.stderr)
        return 1
    except httpx.HTTPError as exc:
        print(f"ERROR de red: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
