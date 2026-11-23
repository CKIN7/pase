# 0003 - Reservas por enlace de Calendly, sin escritura

> **Estado:** Aceptada · **Fecha:** 2026-11-23 · **Decisores:** equipo del proyecto

## Contexto

El restaurante usa Calendly en **plan Free**. Ese plan no da acceso a la API v2 y limita
a un único event type. El asistente debe permitir reservar sin riesgo de doble reserva
ni de disponibilidad inventada. Calendly modela reuniones 1:1, no capacidad de mesas.

## Problema

¿Cómo integrar reservas cuando no hay API disponible y el modelo de datos del proveedor
no representa aforo?

## Opciones consideradas

| Opción | Ventajas | Desventajas |
|---|---|---|
| A. Event type con aforo simulado | una sola integración | requiere plan de pago; no verificado |
| B. Límite de reservas por franja | control propio | duplica la lógica de Calendly y puede desincronizarse |
| C. Enlace con parámetros precargados | cero escritura, cero doble reserva, gratis | el bot no puede confirmar disponibilidad |

## Decisión

**Opción C.** `SchedulingProvider.availability()` devuelve `link_only` con una URL
precargada (`date`, `month`, `name`, `email`, respuestas `a1…`). El bot recoge fecha,
hora, personas, nombre y contacto, muestra un resumen y entrega el enlace. La reserva se
confirma en Calendly, que es la fuente de verdad.

El bot **nunca** afirma que hay mesa. El copy lo dice explícitamente.

## Consecuencias

- **Positivas:** imposible duplicar reserva o inventar disponibilidad; funciona con plan
  Free; `false_availability = 0` por diseño.
- **Negativas:** peor UX que una reserva confirmada en el chat.
- **Seguimiento:** `CalendlyApiProvider` queda como stub. Si el restaurante sube de plan,
  se implementa `availability()` con huecos reales sin tocar el core.

## Evidencia

No aplica: decisión por restricción del plan, no por medición.

## Referencias

- `playbook/rag.md` → Reservas
- `playbook/architecture.md` → Capas
