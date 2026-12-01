"""Registro de derivaciones a humanos (HANDOFF).

Los contactos son **datos del corpus**, no opiniones: `grupos-y-eventos.md`
declara el teléfono 910 000 000, el email de grupos y el de eventos. El test
verifica que lo que hay aquí sigue apareciendo en el corpus — si el restaurante
cambia de contacto, el corpus cambia y este test lo reclama.
"""

from __future__ import annotations

from dataclasses import dataclass

# Del corpus (grupos-y-eventos.md, faq.md, reservas.md).
GENERAL_PHONE = "910 000 000"
GROUP_EMAIL = "hola@lacazueladecarmen.example"
EVENTS_EMAIL = "eventos@lacazueladecarmen.example"


@dataclass(frozen=True)
class HandoffInfo:
    reason: str
    message: str
    contact_label: str
    contact_url: str | None  # mailto: o tel:


def complaint() -> HandoffInfo:
    return HandoffInfo(
        reason="complaint",
        message=(
            "Lamento lo ocurrido: te paso con una persona del restaurante. "
            "Puedes llamarnos al " + GENERAL_PHONE + " o escribir a " + GROUP_EMAIL + "."
        ),
        contact_label="hablar con una persona del restaurante",
        contact_url="tel:+34910000000",
    )


def human_help() -> HandoffInfo:
    """Escape de un bucle de re-preguntas: el cliente no logra dar un dato."""

    return HandoffInfo(
        reason="support",
        message=(
            "Si te resulta más fácil, llámanos al "
            + GENERAL_PHONE
            + " o escríbenos a "
            + GROUP_EMAIL
            + " y lo dejamos cerrado contigo; o repíteme el dato y seguimos aquí."
        ),
        contact_label="hablar con una persona del restaurante",
        contact_url="tel:+34910000000",
    )


def group_size() -> HandoffInfo:
    return HandoffInfo(
        reason="group_size",
        message=(
            "Para grupos de 9 a 20 personas se ofrece un menú cerrado con 48 horas "
            "de antelación: llámanos al "
            + GENERAL_PHONE
            + " o escribe a "
            + GROUP_EMAIL
            + " y lo coordinamos contigo."
        ),
        contact_label="coordinar el menú de grupos con el restaurante",
        contact_url="mailto:" + GROUP_EMAIL,
    )


def private_event() -> HandoffInfo:
    return HandoffInfo(
        reason="private_event",
        message=(
            "Los eventos privados se preparan a medida: tenemos salón para hasta "
            "cuarenta personas. Escribe a " + EVENTS_EMAIL + " con la fecha "
            "aproximada y el número de invitados, o llámanos al " + GENERAL_PHONE + "."
        ),
        contact_label="preparar el presupuesto del evento",
        contact_url="mailto:" + EVENTS_EMAIL,
    )
