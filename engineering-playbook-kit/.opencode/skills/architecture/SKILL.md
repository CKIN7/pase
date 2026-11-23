---
name: Architecture
description: Reglas de capas, dependencias, composition root, validación, errores, persistencia, colas y tests. Úsala al agregar features, endpoints, services, repositorios, migraciones o tests, y al revisar si un cambio respeta la arquitectura.
---

# Arquitectura

Resumen accionable de las reglas de diseño. **Fuente de verdad:**
`playbook/architecture.md` (desde la raíz del repo). Abrir solo la sección que haga
falta.

## Cuándo usarla

- Agregar una feature, endpoint, service, repositorio o job.
- Revisar un cambio y decidir en qué capa va cada cosa.
- Diseñar validación, manejo de errores o tests.
- Evaluar si una dependencia nueva rompe la dirección permitida.

## Dirección de dependencias

```text
HTTP → routes → controllers → services → repositories → DB
                                   ↘ domain
```

| Capa | Hace | No hace |
|------|------|---------|
| `routes` | define endpoints y middleware | lógica de negocio |
| `controllers` | traduce HTTP ↔ caso de uso | SQL, repositorios |
| `services` | reglas y transacciones | Express, `req`/`res` |
| `repositories` | persistencia y mapeo | reglas de negocio |
| `domain` | tipos y reglas puras | I/O |
| `api.ts` | composition root | lógica de negocio |

## Reglas no negociables

- Un solo composition root; dependencias inyectadas por constructor.
- Controller no toca la base; service no importa Express.
- Validar en el borde con Zod (`parse`, no `validate`).
- Errores con `AppError` + handler central; no filtrar stack ni SQL al cliente.
- SQL siempre parametrizado; transacciones en el service.
- Configuración por entorno validada al arrancar.
- Jobs idempotentes, con reintentos y backoff acotados.
- Listados paginados con límite máximo y orden estable.
- Tests aislados: base de test separada, sin depender del orden.

## Flujo para un cambio

1. Identificar la capa que cambia; si toca varias, justificar el límite.
2. Definir el contrato (schema Zod / tipo) antes de implementar.
3. Inyectar dependencias nuevas desde el composition root.
4. Implementar la regla en el service, la persistencia en el repositorio.
5. Agregar tests en la capa correcta (unit del service, integración del endpoint).
6. Verificar que la dirección de dependencias no se invirtió.

## Anti-patrones frecuentes

| Anti-patrón | Alternativa |
|-------------|-------------|
| Controller con SQL | repositorio |
| Service importa `express` | DTOs |
| `new Repository()` dentro del service | inyección desde el root |
| Validar en el service | schema en el borde |
| `SELECT *` y mapeo repetido | proyección + mapper |
| Interpolar input en SQL | parámetros |
| Job no idempotente | clave de idempotencia |
| `process.env` disperso | módulo de config |

## Referencias (leer bajo demanda)

| Necesito... | Sección |
|-------------|---------|
| Tabla de capas completa | `playbook/architecture.md` → Capas |
| Composition root | → Composition root |
| Validación y contratos | → Validación y contratos |
| Errores | → Errores |
| Persistencia y transacciones | → Persistencia |
| Colas y workers | → Asíncrono y colas |
| Configuración | → Configuración |
| Estrategia de tests | → Testing |
| Anti-patrones | → Anti-patrones |
| Checklist de PR | `playbook/checklists/pull-request.md` |

## Verificación

```powershell
npm run typecheck
npm test
```

Si el repo tiene lint o tests de arquitectura, correrlos también.
