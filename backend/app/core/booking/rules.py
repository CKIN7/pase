"""Reglas de negocio de reserva, aplicadas por código sobre lo extraído.

El LLM o el regex proponen valores; aquí se deciden. Cada violación devuelve un
mensaje literal con la regla del corpus, listo para el cliente.

Cambiar reglas = tocar `params.py` + un test (playbook rag.md §6).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time

from app.core.booking import params


@dataclass(frozen=True)
class Violation:
    slot: str
    message: str


def _weekday_name(d: date) -> str:
    return ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"][d.weekday()]


def _closed_date(d: date) -> bool:
    # Vacaciones anuales 1-15 de agosto y festivos fijos (corpus horarios.md).
    if d.month == 8 and 1 <= d.day <= 15:
        return True
    return (d.month, d.day) in {(12, 25), (1, 1)}


def _valid_time(t: time) -> bool:
    minutes = t.hour * 60 + t.minute
    lunch_start = params.LATEST_LUNCH_BOOKING[0] * 60
    lunch_end = params.LATEST_LUNCH_CUTOFF[0] * 60 + params.LATEST_LUNCH_CUTOFF[1]
    dinner_start = params.LATEST_DINNER_BOOKING[0] * 60
    dinner_end = params.LATEST_DINNER_CUTOFF[0] * 60 + params.LATEST_DINNER_CUTOFF[1]
    return lunch_start <= minutes <= lunch_end or dinner_start <= minutes <= dinner_end


def check(
    party_size: int | None, booking_date: date | None, booking_time: time | None
) -> list[Violation]:
    """Valida los valores propuestos contra las reglas del restaurante."""

    violations: list[Violation] = []

    # El grupo de 9+ lo gestiona la máquina (HANDOFF), no es una violación.
    if party_size is not None and party_size < 1:
        violations.append(Violation("party_size", "La reserva es como mínimo para una persona."))

    if booking_date is not None:
        today = datetime.now(UTC).date()
        if booking_date < today:
            violations.append(
                Violation("booking_date", "Ese día ya ha pasado: necesito una fecha futura.")
            )
        elif booking_date.weekday() == 0:
            violations.append(
                Violation("booking_date", "Los lunes cerramos todo el día; elige otro día.")
            )
        elif _closed_date(booking_date):
            violations.append(
                Violation(
                    "booking_date",
                    "Ese día estamos cerrados (vacaciones o festivo); elige otro día.",
                )
            )
        elif (booking_date - today).days > params.MAX_ADVANCE_DAYS:
            violations.append(
                Violation(
                    "booking_date",
                    "Se puede reservar hasta sesenta días antes; elige una fecha más cercana.",
                )
            )

    if booking_time is not None and not _valid_time(booking_time):
        violations.append(
            Violation(
                "booking_time",
                "A esa hora no tomamos reservas: la última de comidas es a las 15:15 "
                "y la última de cenas a las 22:00.",
            )
        )

    return violations


def weekday_name(d: date) -> str:
    """Nombre del día en español, para el resumen en lenguaje natural."""

    return _weekday_name(d)
