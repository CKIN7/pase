"""Configura el horario de reservas del link de KalendMe vía API.

Aplica el horario del corpus (`horarios.md`, espejo de `rules.py`):
lunes cerrado; mar-sáb comidas 13:00-15:15 y cenas 20:00-22:00;
domingo solo comidas.

Lee KALENDME_API_KEY / USER_ID / LINK_ID del entorno o del .env (nunca las
imprime). Uso:

    uv run python scripts/kalendme_horario.py          # aplicar
    uv run python scripts/kalendme_horario.py --dry    # solo mostrar el JSON
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import httpx

# Índices de KalendMe: 0 = domingo … 6 = sábado (docs: "Sunday [0] through Saturday").
# Cada día es una lista de franjas {start, end} en "HH:MM" (hora del perfil del
# restaurante — por eso la zona horaria del perfil debe ser Europe/Madrid).
_COMIDAS = [{"start": "13:00", "end": "15:15"}]
_CENAS = [{"start": "20:00", "end": "22:00"}]

SLOTS_POR_DIA: list[list[dict[str, str]]] = [
    _COMIDAS,        # 0 domingo (solo comidas)
    [],              # 1 lunes: cerrado
    _COMIDAS + _CENAS,  # 2 martes
    _COMIDAS + _CENAS,  # 3 miércoles
    _COMIDAS + _CENAS,  # 4 jueves
    _COMIDAS + _CENAS,  # 5 viernes
    _COMIDAS + _CENAS,  # 6 sábado
]


def _load_env() -> None:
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
    user_id = os.environ.get("KALENDME_USER_ID", "")
    link_id = os.environ.get("KALENDME_LINK_ID", "")
    base = os.environ.get("KALENDME_BASE_URL", "https://www.kalendme.com").rstrip("/")
    if not (api_key and user_id and link_id):
        print(
            "ERROR: hacen falta KALENDME_API_KEY, KALENDME_USER_ID y "
            "KALENDME_LINK_ID (entorno o .env).",
            file=sys.stderr,
        )
        return 1

    body = {"weekAvailability": SLOTS_POR_DIA}
    if "--dry" in sys.argv:
        import json

        print(json.dumps(body, indent=2, ensure_ascii=False))
        return 0

    url = f"{base}/api/v1/users/{user_id}/links/{link_id}"
    try:
        response = httpx.patch(
            url, json=body, headers={"Authorization": f"Bearer {api_key}"}, timeout=15
        )
        response.raise_for_status()
        updated = response.json()
        availability = updated.get("weekAvailability", body["weekAvailability"])
        print("Horario aplicado al link:", availability)
        return 0
    except httpx.HTTPStatusError as exc:
        print(
            f"ERROR HTTP {exc.response.status_code}: {exc.response.text[:400]}\n"
            "(si el formato de weekAvailability difiere, prueba primero --dry "
            "y revisa la respuesta del dashboard)",
            file=sys.stderr,
        )
        return 1
    except httpx.HTTPError as exc:
        print(f"ERROR de red: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
