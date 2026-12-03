# Incrustar el widget de Pase en cualquier web

El widget es un único fichero JS que se construye con `pnpm -C widget build`
(y queda en `widget/dist/pase-widget.js`). No polluye la web anfitriona:
corre dentro de un Shadow DOM y sus estilos no salen de ahí.

## Dos líneas y listo

```html
<script src="https://TU-DOMINIO/pase-widget.js"></script>
<script>
  PaseWidget.mount({ apiUrl: "https://TU-DOMINIO/api", position: "right" });
</script>
```

`PaseWidget.mount` acepta:

| Opción | Default | Qué hace |
|---|---|---|
| `apiUrl` | requerido | Base del backend (SSE en `[apiUrl]/chat`). |
| `position` | `"right"` | Esquina del globo: `"left"` o `"right"`. |
| `startOpen` | `false` | Arrancar con el chat abierto. |
| `target` | `document.body` | Nodo donde montar el host (útil con `document.body` bajo CSP estricto). |

## Multi-tenant: ¿qué tenant soy?

El `tenant_id` **lo resuelve el servidor, nunca el cliente** (contrato
v0.1). El mecanismo actual es la cabecera `X-Tenant`, que la web anfitriona
puede fijar con un proxy inverso:

```nginx
location /api/ {
  proxy_pass http://pase-backend:8000;
  proxy_set_header X-Tenant "cazuela";
}
```

Si la cabecera falta o el tenant no está declarado en `TENANTS_JSON`, la
conversación cae al tenant por defecto (`DEFAULT_TENANT`). Cuando el
despliegue tenga dominio por restaurante (PR de despliegue, fase 6), el
mapeo dominio → tenant se hará en la entrada, sin que la web anfitriona
tenga que saber nada.

## Declarar un restaurante (tenant)

En `.env` (o el gestor de secretos del despliegue):

```
TENANTS_JSON=[{"tenant_id":"cazuela","display_name":"La Cazuela de Carment","scheduling_provider":"kalendme","scheduling_url":"https://www.kalendme.com/es/<usuario>/<link>","scheduling_extra":{"KALENDME_USER_ID":"...","KALENDME_LINK_ID":"..."}}]
```

- `scheduling_provider`: `kalendme` (API real) o `calendly_link` (sin API).
- Si a un tenant le faltan piezas de KalendMe, **degrada a link-only con
  warning** — la reserva no se bloquea por un error de configuración.
- El corpus compartido vive en `DEFAULT_TENANT`; el corpus por tenant y su
  admin llegan con el PR de admin de corpus (fase 6).

## Onboarding de un restaurante nuevo (checklist corto)

1. Ejecuta `scripts/kalendme_ids.py` con su cuenta → user_id y link_id.
2. Configura el horario con `scripts/kalendme_horario.py` (o su dashboard).
3. Verifica las reservas con `scripts/kalendme_reservas.py <desde> <hasta>`.
4. Añade su entrada a `TENANTS_JSON` (y redeploy o reload de la app).
5. Entrega a la web las dos líneas de arriba + el `X-Tenant` en su proxy.
