# 0006 - Multi-tenant desde el primer commit

> **Estado:** Aceptada · **Fecha:** 2026-11-23 · **Decisores:** equipo del proyecto

## Contexto

El primer cliente es un restaurante. El objetivo declarado es adaptar el proyecto para
venderlo a más. La configuración que cambia entre clientes es amplia: corpus, URL de
Calendly, tono, idiomas, horarios, tamaño máximo de grupo, teléfono de contacto.

## Problema

¿Se construye para un cliente y se generaliza después, o se introduce `tenant_id` desde
el principio aunque hoy parezca excesivo?

## Opciones consideradas

| Opción | Ventajas | Desventajas |
|---|---|---|
| Single-tenant y generalizar después | menos ruido inicial | toca el 60% del código más adelante |
| Multi-tenant desde el inicio | coste bajo ahora, producto listo | una columna y un filtro más desde el día 1 |

## Decisión

`tenant_id` en todas las tablas, colecciones, sesiones y trazas. Config por tenant en
`tenants.config_json`, con defaults en código. En Qdrant, colección por tenant:
`chunks_<tenant>_<modelo>_<dim>`.

`tenant_id` se resuelve **en el servidor** (subdominio, cabecera firmada o configuración
de despliegue), nunca desde un campo del cuerpo enviado por el cliente.

## Consecuencias

- **Positivas:** onboarding de un cliente nuevo es un registro y un corpus, no un fork;
  el aislamiento se puede testear; el widget declara `data-tenant`.
- **Negativas:** disciplina constante en repositorios y retrieval; riesgo de fuga si se
  olvida un filtro.
- **Seguimiento:** test de aislamiento obligatorio (dos tenants, mismo término, sin
  contaminación) y revisión de que toda query de Qdrant filtre por tenant.

## Referencias

- `playbook/architecture.md` → Persistencia
- `playbook/checklists/pull-request.md` → Datos y operación
