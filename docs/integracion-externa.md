# Correos de pedidos — integración externa (#40)

## Qué hace esta entrega

Con `NOTIFICATIONS_ENABLED=true`, registrar un pedido guarda también un aviso
`pedido.registrado`. Cancelarlo guarda otro, `pedido.cancelado`. Cada aviso se
inserta en la misma transacción que el pedido y su movimiento de stock. No se
llama al proveedor dentro de la compra. Si falla la persistencia del aviso, se
revierte la operación entera; si falla después el envío externo, el pedido ya
confirmado permanece guardado.

En este proyecto «confirmación» significa confirmación de registro, aunque el
pedido quede pendiente. Completar un pedido no genera otro correo en esta
entrega. Repetir una cancelación es rechazado por las reglas existentes y no
crea otro aviso. No se generan avisos retroactivos para pedidos anteriores.

Esta versión solo admite pruebas: todos los mensajes llevan `[PRUEBA]` y su
destinatario es el configurado, nunca el correo de la ficha del cliente. No es
una configuración de envío a clientes de producción. Tampoco incluye doble
factor ni envía contraseñas.

## Elección del proveedor

Decisión: 29 de noviembre de 2026. Presupuesto: plan gratuito, una aplicación
individual con FastAPI, PostgreSQL y cliente HTTPX2 ya instalado. No se añade
un SDK ni otro servidor de colas para esta entrega.

| Opción | Coste inicial y recurrente de la prueba | Ventaja | Motivo de selección o descarte aquí |
|---|---|---|---|
| Resend, elegido | Free: 3.000 correos/mes, máximo 100/día | API HTTP, entrega real al correo de la cuenta y claves de idempotencia | Permite demostrar la integración sin comprar un dominio para esta prueba |
| Mailtrap Sandbox | Free: 50 pruebas/mes | Captura correos sin entregarlos a destinatarios reales | Es útil para inspección, pero no demuestra recepción en Gmail mediante su sandbox gratuito |
| Brevo | Free: 300 correos/día | API y modo sandbox | Su sandbox valida sin enviar ni crear registro del mensaje; preferimos comprobar la entrega real de la demostración |

Fuentes: [tarifas Resend](https://resend.com/pricing),
[restricción del remitente de pruebas](https://resend.com/docs/knowledge-base/403-error-resend-dev-domain),
[tarifas Mailtrap Sandbox](https://mailtrap.io/pricing/?tab=email-sandbox),
[tarifas Brevo](https://help.brevo.com/hc/en-us/articles/208589409-About-Brevo-s-pricing-plans),
[sandbox Brevo](https://developers.brevo.com/docs/using-sandbox-mode).

La cuenta gratuita de Resend no equivale a poder enviar como Gmail. El remitente
de esta prueba es `PhreneticShoes <onboarding@resend.dev>` y el destinatario real
debe ser el correo de la cuenta Resend. Enviar a otros clientes exige verificar
un dominio propio y revisar esta decisión. Revisar también si cambian cuotas,
costes, volumen o requisitos de entrega. No se contratan planes de pago.

## Preparación y configuración

1. En pgAdmin, seleccionar la base de desarrollo y ejecutar una sola vez
   `database/006_notificaciones.sql`. Añade `notificaciones` e índice; no borra
   ni modifica filas comerciales. No ejecutar de nuevo si la tabla ya existe.
   La API no crea ni migra tablas al arrancar.
2. Crear una clave Resend con permiso **Sending access**, sin Full access.
3. Guardar los valores en `.env`, que Git ignora:

```dotenv
NOTIFICATIONS_ENABLED=true
NOTIFICATIONS_TEST_TO=tu_correo_de_la_cuenta_resend
RESEND_API_KEY=tu_clave_local
NOTIFICATIONS_TIMEOUT_SECONDS=5
```

El ejemplo del repositorio permanece desactivado y sin credenciales. No copiar
la clave en issues, capturas, commits o comandos de consola. El timeout es
finito. Las redirecciones HTTP no se siguen y el destino del proveedor es fijo.

Si está desactivado, las compras conservan el comportamiento previo y no crean
avisos nuevos. El comando de envío también queda bloqueado. Una clave inválida
o una configuración activada sin destinatario es un error de configuración;
corregirla antes de usar pedidos.

## Cómo probarlo en tu equipo

Desde la raíz de Phrenetic_Shoes y con `.venv` activado:

```bash
# Solo cuenta pendientes; no envía nada.
python -m app.deliver_notifications

# Procesa como máximo un pendiente. Sí puede enviar un correo real de prueba.
python -m app.deliver_notifications --send --limit 1
```

Registrar un pedido desde la interfaz genera el aviso si la función está
activada. Para una demostración, usar datos ficticios de una base aislada:
crear pedidos en desarrollo sí afecta a su stock. El comando no se ejecuta
automáticamente desde una petición web. Mantenerlo separado también prepara el
futuro contenedor o proceso de trabajo.

En pgAdmin se pueden revisar estados sin mostrar destinatarios ni contenido:

```sql
SELECT id, pedido_id, tipo, estado, intentos, fecha_creacion,
       fecha_intento, proveedor_id, error_codigo
FROM notificaciones
ORDER BY fecha_creacion DESC;
```

## Estados y límites de esta entrega

| Estado | Significado |
|---|---|
| pendiente | Guardado y aún no reclamado |
| enviando | Reclamado antes de contactar con el proveedor |
| aceptada | Resend devolvió un identificador válido; no acredita por sí solo recepción en el buzón |
| fallida | Rechazo, cuota o destino distinto del autorizado |
| incierta | Timeout, error de servidor o respuesta incompleta: puede haberse enviado |

El proceso reclama una fila con bloqueo y `SKIP LOCKED`, guarda `enviando` y
el intento antes de contactar con Resend. Otro proceso no vuelve a reclamarla.
Cada mensaje lleva su propia clave de idempotencia y un contenido congelado.
Cambiar el destinatario configurado bloquea avisos anteriores dirigidos a otra
dirección, en lugar de redirigirlos o enviar a un destino no autorizado.

Todavía no hay reintentos ni recuperación automática. Una caída después de
reclamar puede dejar `enviando`; un fallo después de enviar y antes de guardar
el resultado exige revisión. No cambiar esos estados a pendiente a mano.
La #41 implementará planificación y recuperación acotadas. Resend conserva
las claves de idempotencia durante 24 horas: no es garantía de ausencia de
duplicados fuera de esa ventana. Véase [idempotencia oficial](https://resend.com/docs/dashboard/emails/idempotency-keys).

## Archivos y lectura del código

- `database/006_notificaciones.sql`: crea la tabla técnica de avisos. La clave
  única por pedido y tipo impide guardar dos avisos del mismo evento.
- `app/modelos/notificacion.py`: mapea la tabla con SQLAlchemy; el contenido del
  mensaje queda en JSONB. Contiene datos de contacto y debe tratarse como dato
  privado, también en copias de seguridad. No se expone por Swagger.
- `app/config/settings.py`: valida activación, destinatario, clave oculta y timeout.
- `app/services/notifications.py`: `enqueue_order_notification` compone el aviso
  sin enviarlo ni confirmar transacciones. `send_resend` realiza la petición
  HTTP. `deliver_one` reclama un aviso, intenta entregarlo y guarda el resultado.
- `app/services/pedidos.py`: llama al registro del aviso antes de los commits de
  alta y cancelación, junto con los cambios de stock.
- `app/deliver_notifications.py`: comando de consulta por defecto y envío con
  `--send`, límite de 1 a 20 mensajes por ejecución.
- `app/db/prepare_tests.py`: añade la tabla solo al preparar la base de pruebas.
- `app/tests/test_notifications.py`: prueba transacciones, contenido histórico,
  destinos, permisos de configuración, respuesta del proveedor, timeout y errores.

Los errores guardan códigos fijos y los logs solo el estado; nunca se vuelca la
respuesta del proveedor, la clave ni el contenido del mensaje. No hay endpoints
nuevos ni permisos HTTP adicionales.

## Evidencia

Las pruebas automáticas usan un transporte simulado de HTTPX2 y PostgreSQL de
tests; nunca la clave real. La fixture general desactiva correos aunque `.env`
esté activado. La demostración real se realizó con un pedido ficticio de 49,90
EUR en una base UUID temporal independiente de desarrollo. Se envió un único
correo de registro a la dirección de la cuenta; Resend mostró **delivered**.
La recepción también fue confirmada por el titular de la cuenta.
La base temporal se eliminó y se comprobó su ausencia. No demuestra que todos
los proveedores o buzones futuros acepten mensajes.

No publicar el destinatario personal ni la clave en evidencias del repositorio.
La #41 continúa pendiente.

Resultado final: **1077 pruebas superadas** con PostgreSQL y Redis reales,
sin casos omitidos. Los 32 casos de notificaciones y evolución de esquema
pasaron, incluyendo dos trabajadores concurrentes en una base UUID aislada.
`pip check` y `git diff --check` correctos. La consulta del comando en
desarrollo mostró cero avisos pendientes sin enviar ningún mensaje.
