"""Extracción determinista de slots: texto natural → valores.

Sin LLM, sin ambigüedad silenciosa: lo que no reconoce, no lo extrae — y la
máquina vuelve a preguntar. Las reglas de negocio (horarios, lunes, 60 días)
viven en `rules.py`; aquí solo se parsea lo que el cliente dijo.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, time, timedelta

from app.core.booking.machine import SlotUpdates

_WORD_NUMBERS = {
    "una": 1,
    "un": 1,
    "uno": 1,
    "dos": 2,
    "tres": 3,
    "cuatro": 4,
    "cinco": 5,
    "seis": 6,
    "siete": 7,
    "ocho": 8,
    "nueve": 9,
    "diez": 10,
    "once": 11,
    "doce": 12,
    "trece": 13,
    "catorce": 14,
    "quince": 15,
    "dieciséis": 16,
    "dieciseis": 16,
    "diecisiete": 17,
    "dieciocho": 18,
    "diecinueve": 19,
    "veinte": 20,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
}

_WEEKDAYS = {
    "lunes": 0,
    "martes": 1,
    "miercoles": 2,
    "jueves": 3,
    "viernes": 4,
    "sabado": 5,
    "domingo": 6,
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}

_MONTHS = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12,
}

_SIZE_PATTERNS = (
    re.compile(
        r"\b(?:somos|para|mesa (?:de|para)|(?:a nombre de )?grupo de)\s+(\d{1,2})\b", re.IGNORECASE
    ),
    re.compile(r"\b(\d{1,2})\s*(?:personas|pax|comensales|people|guests)\b", re.IGNORECASE),
    re.compile(r"\b(?:somos|para)\s+(" + "|".join(_WORD_NUMBERS) + r")\b", re.IGNORECASE),
    re.compile(r"\b(" + "|".join(_WORD_NUMBERS) + r")\s+personas\b", re.IGNORECASE),
)

_TIME_COLON = re.compile(r"\b(\d{1,2})[:h](\d{2})\b")
_TIME_NAKED = re.compile(r"\ba las\s+(\d{1,2})(?:\s*y\s*(media|cuarto))?\b", re.IGNORECASE)
_TIME_MERIDIEM = re.compile(
    r"\b(\d{1,2})(?:[:h](\d{2}))?\s*(de la tarde|de la noche|pm|de la mañana|de la mañana|am)\b",
    re.IGNORECASE,
)

_DATE_NUMERIC = re.compile(r"\b(\d{1,2})[/\-](\d{1,2})(?:[/\-](\d{2,4}))?\b")
_DATE_TEXTUAL = re.compile(
    r"\b(\d{1,2})\s+de\s+(" + "|".join(_MONTHS) + r")(?:\s+de\s+(\d{4}))?\b",
    re.IGNORECASE,
)
_WEEKDAY_RE = re.compile(
    r"\b(el\s+)?(pr[óo]ximo\s+)?(este\s+)?(" + "|".join(_WEEKDAYS) + r")\b", re.IGNORECASE
)
# 'martes 15' / 'el lunes 14': el número es el día del mes que cae en ese weekday.
_WEEKDAY_DAY_RE = re.compile(
    r"\b(el\s+)?(pr[óo]ximo\s+)?(este\s+)?("
    + "|".join(_WEEKDAYS)
    + r")\s+(\d{1,2})\b",
    re.IGNORECASE,
)


def _fold(text: str) -> str:
    import unicodedata

    normalized = unicodedata.normalize("NFD", text.lower())
    return "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")


def _next_weekday(today: date, target: int, include_today: bool = False) -> date:
    days_ahead = (target - today.weekday()) % 7
    if days_ahead == 0 and not include_today:
        days_ahead = 7
    return today + timedelta(days=days_ahead)


def _weekday_with_monthday(today: date, target: int, month_day: int) -> date | None:
    """La fecha futura que cae en `target` weekday y es día `month_day` del mes.

    'martes 15' no es 'el próximo martes': es el día 15, que resulta ser martes.
    Se busca en los próximos ~5 ciclos de ese weekday (un mes y medio); si no
    existe tal combinación (31 de febrero), devuelve None y el llamador degrada
    al weekday a secas. Fail closed.
    """

    candidate = _next_weekday(today, target)
    for _ in range(5):
        if candidate.day == month_day:
            return candidate
        candidate += timedelta(days=7)
    return None


def _normalize_time(hour: int, minute: int) -> time | None:
    """Hora válida o None: fuera de rango NO se normaliza con módulos.

    'a las 25:00' significa que el cliente no escribió una hora — convertirlo
    en 01:00 sería entender otra cosa en silencio. Fail closed.
    """

    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return time(hour=hour, minute=minute)


class DeterministicExtractor:
    """Implementa el Protocol SlotExtractor de `flow.py`. Cero LLM."""

    def extract(self, text: str, wanted: list[str], primary: str | None = None) -> SlotUpdates:
        """`primary` es el slot que la máquina acaba de preguntar (modo respuesta)."""

        folded = _fold(text)
        today = datetime.now(UTC).date()

        time_value = self._extract_time(folded) if "booking_time" in wanted else None
        date_value = self._extract_date(folded, today) if "booking_date" in wanted else None
        size_value = self._extract_size(folded) if "party_size" in wanted else None
        name_value = self._extract_name(text) if "name" in wanted else None
        contact_value = self._extract_contact(text) if "contact" in wanted else None

        # Modo respuesta: el mensaje del cliente responde a la pregunta abierta
        # ("de Testeo local" es un nombre), aunque queden más slots por preguntar.
        if primary is None and len(wanted) == 1:
            primary = wanted[0]
        if primary is not None:
            if primary == "name" and name_value is None:
                name_value = self._name_from_answer(text)
            elif primary == "contact" and contact_value is None:
                contact_value = self._contact_from_answer(text)
            elif primary == "party_size" and size_value is None:
                size_value = self._size_from_answer(text)
            elif primary == "booking_time" and time_value is None:
                time_value = self._time_from_answer(folded)

        return SlotUpdates(
            party_size=size_value,
            booking_date=date_value,
            booking_time=time_value,
            name=name_value,
            contact=contact_value,
        )

    _ANSWER_ONLY_NUMBER = re.compile(r"^\s*(\d{1,2})\s*$")
    _ANSWER_ONLY_TIME = re.compile(r"^\s*(\d{1,2})(?:[:.](\d{2}))?\s*h?\s*$")

    _NOT_A_NAME = {
        "no",
        "no se",
        "si",
        "si claro",
        "vale",
        "ok",
        "okay",
        "nada",
        "x",
        "na",
        "n/a",
        "no importa",
        "cualquier",
        "cualquiera",
    }

    def _name_from_answer(self, text: str) -> str | None:
        """Respuesta directa a '¿A nombre de quién?': el texto es el nombre.

        El resumen que el cliente confirma antes del enlace es la revisión
        humana: valores raros se ven ahí y se corrigen con un 'no'.
        """

        cleaned = re.sub(
            r"^(?:soy|de|es|me llamo|mi nombre es|a nombre de)\s+",
            "",
            text.strip(),
            flags=re.IGNORECASE,
        )
        cleaned = cleaned.strip(" .,;:!\u00a1?")
        if _fold(cleaned) in self._NOT_A_NAME:
            return None
        words = [w for w in cleaned.split() if w][:3]
        if not words or any(any(ch.isdigit() for ch in w) for w in words):
            return None
        return " ".join(w.capitalize() for w in words)

    def _contact_from_answer(self, text: str) -> str | None:
        """Respuesta directa a '¿teléfono o email?': email o teléfono en el texto."""

        return self._extract_contact(text)

    def _size_from_answer(self, text: str) -> int | None:
        """Respuesta directa a '¿para cuántas?': un número solo.

        También acepta el número en palabras ("cuatro").
        """

        match = self._ANSWER_ONLY_NUMBER.match(_fold(text))
        if match:
            value = int(match.group(1))
            return value if 1 <= value <= 20 else None
        for word, value in _WORD_NUMBERS.items():
            if _fold(text) == word:
                return value
        return None

    def _time_from_answer(self, folded: str) -> time | None:
        """Respuesta directa a '¿a qué hora?': '21', '21:00', '21h'."""

        match = self._ANSWER_ONLY_TIME.match(folded)
        if match:
            return _normalize_time(int(match.group(1)), int(match.group(2) or 0))
        return None

    def _extract_time(self, folded: str) -> time | None:
        match = _TIME_MERIDIEM.search(folded)
        if match:
            hour = int(match.group(1))
            minute = int(match.group(2) or 0)
            meridiem = match.group(3).lower()
            if meridiem in {"de la tarde", "de la noche", "pm"} and hour < 12:
                hour += 12
            return _normalize_time(hour, minute)

        match = _TIME_COLON.search(folded)
        if match:
            return _normalize_time(int(match.group(1)), int(match.group(2)))

        match = _TIME_NAKED.search(folded)
        if match:
            hour = int(match.group(1))
            minute = 30 if match.group(2) == "media" else (15 if match.group(2) == "cuarto" else 0)
            return _normalize_time(hour, minute)
        return None

    def _extract_date(self, folded: str, today: date) -> date | None:
        if "pasado manana" in folded:
            return today + timedelta(days=2)
        if "manana" in folded:
            return today + timedelta(days=1)
        if "hoy" in folded:
            return today

        match = _DATE_TEXTUAL.search(folded)
        if match:
            day = int(match.group(1))
            month = _MONTHS[match.group(2)]
            year = int(match.group(3)) if match.group(3) else today.year
            candidate = date(year, month, day)
            if candidate < today:
                candidate = date(year + 1, month, day)
            return candidate

        match = _DATE_NUMERIC.search(folded)
        if match:
            day, month = int(match.group(1)), int(match.group(2))
            year = int(match.group(3)) if match.group(3) else today.year
            if year < 100:
                year += 2000
            try:
                candidate = date(year, month, day)
            except ValueError:
                return None
            if candidate < today:
                candidate = date(year + 1, month, day)
            return candidate

        match = _WEEKDAY_DAY_RE.search(folded)
        if match:
            resolved = _weekday_with_monthday(
                today, _WEEKDAYS[match.group(4)], int(match.group(5))
            )
            if resolved is not None:
                return resolved
            # Día imposible (p. ej. 'lunes 31' en un mes sin él): se ignora el
            # número y cae al comportamiento del weekday a secas.

        match = _WEEKDAY_RE.search(folded)
        if match:
            target = _WEEKDAYS[match.group(4)]
            include_today = "este" in (match.group(3) or "")
            return _next_weekday(today, target, include_today)
        return None

    def _extract_size(self, folded: str) -> int | None:
        for pattern in _SIZE_PATTERNS:
            match = pattern.search(folded)
            if match:
                raw = match.group(1)
                return int(raw) if raw.isdigit() else _WORD_NUMBERS.get(raw)
        return None

    _NAME_RE = re.compile(
        r"\b(?:a nombre de|nombre de)\s+"
        r"([A-ZÁÉÍÓÚÑ][\wáéíóúñÁÉÍÓÚÑ]+(?:\s+[A-ZÁÉÍÓÚÑ][\wáéíóúñÁÉÍÓÚÑ]+)?)"
    )

    def _extract_name(self, text: str) -> str | None:
        match = self._NAME_RE.search(text)
        return match.group(1) if match else None

    _PHONE_RE = re.compile(r"\b\+?\d(?:[\s-]?\d){6,14}\b")
    _DATE_LIKE = re.compile(r"\d{2}-\d{2}-\d{2,4}")

    def _extract_contact(self, text: str) -> str | None:
        email = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", text)
        if email:
            return email.group(0)
        # Teléfono: 7-15 dígitos, separadores opcionales, prefijo internacional
        # cualquiera (no solo España). Fail closed: nada parecido a una fecha
        # (dd-mm-aaaa) cuenta como teléfono.
        for match in self._PHONE_RE.finditer(text):
            raw = match.group(0)
            if self._DATE_LIKE.fullmatch(raw):
                continue
            digits = re.sub(r"\D", "", raw)
            if 7 <= len(digits) <= 15:
                return digits
        return None
