"""Lista las reservas (calendar-events) creadas en KalendMe.

Verificación rápida de que las reservas creadas por Pase existen en KalendMe,
aunque la app web del plan individual no tenga vista de reservas.

    uv run python scripts/kalendme_reservas.py            # próximos 30 días
    uv run python scripts/kalendme_reservas.py 2026-12-01 2026-12-31
"""

from __future__ import annotations

import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx

TZ = os.environ.get("KALENDME_TIME_ZONE", "Europe/Madrid")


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
    base = os.environ.get("KALENDME_BASE_URL", "https://www.kalendme.com").rstrip("/")
    if not (api_key and user_id):
        print("ERROR: falta KALENDME_API_KEY o KALENDME_USER_ID", file=sys.stderr)
        return 1

    # La API no acepta rangos de más de 5 semanas (error 1038): 4 semanas de
    # margen por defecto cubren cualquier reserva razonable.
    from_date = (
        date.fromisoformat(sys.argv[1]) if len(sys.argv) > 2 else date.today() - timedelta(days=7)
    )
    to_date = (
        date.fromisoformat(sys.argv[2]) if len(sys.argv) > 2 else date.today() + timedelta(days=21)
    )
    tz = ZoneInfo(TZ)
    params = {
        "startTimestamp": int(
            datetime.combine(from_date, datetime.min.time(), tzinfo=tz).timestamp() * 1000
        ),
        "endTimestamp": int(
            datetime.combine(to_date, datetime.min.time(), tzinfo=tz).timestamp() * 1000
        ),
    }

    try:
        response = httpx.get(
            f"{base}/api/v1/users/{user_id}/calendar-events",
            params=params,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=15,
        )
        response.raise_for_status()
        data = response.json()
    except httpx.HTTPStatusError as exc:
        print(f"ERROR HTTP {exc.response.status_code}: {exc.response.text[:300]}", file=sys.stderr)
        return 1
    except httpx.HTTPError as exc:
        print(f"ERROR de red: {exc}", file=sys.stderr)
        return 1

    events = (
        data
        if isinstance(data, list)
        else data.get("events", data.get("calendarEvents", data.get("data", [])))
    )
    if not events:
        print(f"Sin reservas entre {from_date} y {to_date}.")
        return 0
    for event in events:
        start_ms = event.get("startTimestamp")
        when = (
            datetime.fromtimestamp(start_ms / 1000, tz=tz).strftime("%d/%m/%Y %H:%M")
            if start_ms
            else "?"
        )
        guests = ", ".join(event.get("guests") or [])
        print(
            f"• {when} — {event.get('mainGuestName', '?')} "
            f"[{guests or 'sin email'}] id={event.get('id')} "
            f"— {event.get('title', event.get('description', ''))}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
