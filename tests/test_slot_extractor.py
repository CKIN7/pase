"""El extractor determinista y las reglas de negocio de reserva."""

from datetime import date, time

from app.core.booking import rules
from app.core.booking.extractor import DeterministicExtractor

EXTRACTOR = DeterministicExtractor()
ALL = ["party_size", "booking_date", "booking_time", "name", "contact"]


# --------------------------------------------------------------- extracción


def test_size_with_digits_and_context() -> None:
    updates = EXTRACTOR.extract("mesa para 4 el viernes", ALL)
    assert updates.party_size == 4


def test_size_with_words() -> None:
    assert EXTRACTOR.extract("somos cuatro personas", ALL).party_size == 4
    assert EXTRACTOR.extract("para dos", ALL).party_size == 2


def test_size_ignores_time_numbers() -> None:
    # "a las 20:00" no es un tamaño de grupo.
    updates = EXTRACTOR.extract("a las 20:00", ALL)
    assert updates.party_size is None
    assert updates.booking_time == time(20, 0)


def test_time_colon_and_h() -> None:
    assert EXTRACTOR.extract("a las 20:30", ALL).booking_time == time(20, 30)
    assert EXTRACTOR.extract("para las 14h00", ALL).booking_time == time(14, 0)


def test_time_with_meridiem() -> None:
    assert EXTRACTOR.extract("a las 8 de la tarde", ALL).booking_time == time(20, 0)
    assert EXTRACTOR.extract("at 9 pm", ALL).booking_time == time(21, 0)


def test_date_weekday() -> None:
    updates = EXTRACTOR.extract("el sábado", ALL)
    assert updates.booking_date is not None
    assert updates.booking_date.weekday() == 5


def test_date_textual_with_month() -> None:
    updates = EXTRACTOR.extract("el 5 de diciembre", ALL)
    assert updates.booking_date is not None
    assert updates.booking_date.day == 5 and updates.booking_date.month == 12


def test_date_numeric() -> None:
    updates = EXTRACTOR.extract("el 05/12/2026", ALL)
    assert updates.booking_date == date(2026, 12, 5)


def test_date_tomorrow() -> None:
    updates = EXTRACTOR.extract("mañana", ALL)
    assert updates.booking_date is not None
    assert updates.booking_date > date.today()


def test_name_after_phrase() -> None:
    updates = EXTRACTOR.extract("a nombre de Carmen Rodríguez", ALL)
    assert updates.name == "Carmen Rodríguez"


def test_contact_email_and_phone() -> None:
    updates = EXTRACTOR.extract("mi email es carmen@example.com", ALL)
    assert updates.contact == "carmen@example.com"
    updates = EXTRACTOR.extract("mi teléfono es 910 000 000", ALL)
    assert updates.contact == "910000000"


def test_out_of_range_time_is_not_extracted() -> None:
    # "a las 25:00" no se convierte en 01:00: fail closed.
    assert EXTRACTOR.extract("a las 25:00", ALL).booking_time is None
    assert EXTRACTOR.extract("20:99", ALL).booking_time is None


def test_misspelled_words_extract_nothing_and_reask() -> None:
    # Erratas: el extractor no adivina; la máquina repetirá la pregunta.
    assert EXTRACTOR.extract("somos cuator personas", ALL).party_size is None
    assert EXTRACTOR.extract("el miércole", ALL).booking_date is None
    # Sin tilde sí funciona: el extractor pliega acentos.
    assert EXTRACTOR.extract("el miercoles", ALL).booking_date is not None


def test_answer_mode_name_takes_the_whole_message() -> None:
    # El bot preguntó "¿A nombre de quién?": la respuesta entera es el nombre.
    # "carlos" a secas es el caso de uso real más común (lo destapó la web).
    assert EXTRACTOR.extract("carlos", ["name"]).name == "Carlos"
    assert EXTRACTOR.extract("de Testeo local", ["name"]).name == "Testeo Local"
    assert EXTRACTOR.extract("soy Carmen", ["name"]).name == "Carmen"
    assert EXTRACTOR.extract("a nombre de Carmen Rodríguez", ["name"]).name == "Carmen Rodríguez"


def test_answer_mode_size_and_time_take_a_bare_value() -> None:
    assert EXTRACTOR.extract("4", ["party_size"]).party_size == 4
    assert EXTRACTOR.extract("cuatro", ["party_size"]).party_size == 4
    assert EXTRACTOR.extract("21", ["booking_time"]).booking_time == time(21, 0)
    assert EXTRACTOR.extract("21:00", ["booking_time"]).booking_time == time(21, 0)


def test_answer_mode_does_not_invent() -> None:
    assert EXTRACTOR.extract("25:00", ["booking_time"]).booking_time is None
    # Respuestas triviales no son un nombre...
    assert EXTRACTOR.extract("no sé", ["name"]).name is None
    assert EXTRACTOR.extract("vale", ["name"]).name is None
    # ...y una palabra rara sí (la revisión humana es el resumen a confirmar).
    assert EXTRACTOR.extract("mesa", ["name"]).name == "Mesa"
    assert EXTRACTOR.extract("no sé", ["party_size"]).party_size is None


def test_unrecognized_text_extracts_nothing() -> None:
    updates = EXTRACTOR.extract("¿hacen falta reservas?", ALL)
    assert updates.non_empty() == {}


# ---------------------------------------------------------------- reglas


def test_rule_monday_closed() -> None:
    monday = date(2026, 12, 7)  # un lunes
    violations = rules.check(4, monday, time(20, 0))
    assert any("lunes cerramos" in v.message for v in violations)


def test_rule_late_time_rejected() -> None:
    violations = rules.check(4, date(2026, 12, 5), time(23, 30))
    assert any("22:00" in v.message for v in violations)


def test_rule_time_between_services_rejected() -> None:
    violations = rules.check(4, date(2026, 12, 5), time(18, 0))
    assert violations


def test_rule_valid_times_accepted() -> None:
    assert rules.check(4, date(2026, 12, 5), time(14, 30)) == []
    assert rules.check(4, date(2026, 12, 5), time(21, 30)) == []


def test_rule_max_advance_days() -> None:
    far = date.today().replace(year=date.today().year + 2)
    violations = rules.check(4, far, time(20, 0))
    assert any("sesenta días" in v.message for v in violations)


def test_rule_past_date_rejected() -> None:
    violations = rules.check(4, date(2020, 1, 1), time(20, 0))
    assert any("ha pasado" in v.message for v in violations)


# ------------------------------------------------ teléfono internacional (capa A)


def test_phone_accepts_international_formats() -> None:
    # Venezolano sin separadores (el caso real del usuario).
    assert EXTRACTOR.extract("04128884412", ALL).contact == "04128884412"
    # Con prefijo y separadores.
    assert EXTRACTOR.extract("+58 412 8884412", ALL).contact == "584128884412"
    assert EXTRACTOR.extract("612 345 678", ALL).contact == "612345678"
    assert EXTRACTOR.extract("+34 910-000-000", ALL).contact == "34910000000"


def test_phone_rejects_date_like_sequences() -> None:
    # Una fecha con guiones no es un teléfono: el slot de fecha lo recoge.
    updates = EXTRACTOR.extract("mesa para 4 el 03-12-2026", ALL)
    assert updates.contact is None
    assert updates.booking_date is not None


def test_phone_rejects_short_or_junk_numbers() -> None:
    assert EXTRACTOR.extract("mesa para 4 a las 21:00", ALL).contact is None
    assert EXTRACTOR.extract("123456", ALL).contact is None  # 6 dígitos, pocos


def test_email_with_broken_domain_is_not_extracted() -> None:
    # 'juanitogg@.eo.com' no es un email: fail closed, se vuelve a preguntar.
    assert EXTRACTOR.extract("juanitogg@.eo.com", ["contact"]).contact is None


# ------------------------------------- weekday + día del mes ('martes 15')


def test_weekday_with_month_day_is_a_concrete_date() -> None:
    from datetime import date

    # 'martes 15' → el día 15 que cae en martes, no el próximo martes.
    value = EXTRACTOR.extract("mesa para 2 el martes 15", ALL, primary="booking_date")
    resolved = value.booking_date
    # el extractor usa 'hoy' real; comprobamos invariantes, no fecha fija:
    import app.core.booking.extractor as ex

    real_today = date.today()
    expected = ex._weekday_with_monthday(real_today, 1, 15)
    assert resolved == expected
    assert resolved is not None and resolved.weekday() == 1 and resolved.day == 15
    assert resolved > real_today


def test_weekday_with_impossible_day_falls_back() -> None:
    # No existe un día 31 que caiga en martes en el mes cercano válido → degrada.
    value = EXTRACTOR.extract("martes 31", ALL, primary="booking_date")
    assert value.booking_date is not None  # próximo martes, comportamiento antiguo
