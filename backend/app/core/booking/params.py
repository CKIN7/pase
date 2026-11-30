"""Reglas de reserva, en código, no en el prompt.

Cambiar cualquiera de estos valores exige un test y la puerta del eval
(`booking_slot_accuracy`, `false_availability`), no un edito del prompt.
Fuentes: corpus/es/reservas.md y corpus/es/grupos-y-eventos.md.
"""

MAX_ONLINE_PARTY_SIZE = 8  # reservas online: hasta ocho personas
GROUP_MIN_SIZE = 9  # de nueve a veinte: menú cerrado con 48 h → HANDOFF

# Última reserva admitida por servicio (la cocina cierra comandas antes).
LATEST_LUNCH_BOOKING = (13, 0)  # 13:00 — primera comida
LATEST_LUNCH_CUTOFF = (15, 15)
LATEST_DINNER_BOOKING = (20, 0)  # 20:00 — primera cena
LATEST_DINNER_CUTOFF = (22, 0)

MAX_ADVANCE_DAYS = 60  # hasta sesenta días antes
