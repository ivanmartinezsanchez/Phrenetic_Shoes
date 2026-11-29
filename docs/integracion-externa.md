# Correos de pedidos — integración externa (#40 y #41)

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

Para procesar continuamente los avisos y sus reintentos vencidos:

```bash
python -m app.deliver_notifications --send --watch --limit 1
```

Este comando sí puede enviar correos reales al destinatario de pruebas. Parar
con Ctrl+C. No se instala un servicio ni se arranca este proceso automáticamente.
Sin él, se puede ejecutar periódicamente la pasada única con `--send`; el
calendario se conserva entre ejecuciones. `--watch` sin `--send` es rechazado.

Registrar un pedido desde la interfaz genera el aviso si la función está
activada. Para una demostración, usar datos ficticios de una base aislada:
crear pedidos en desarrollo sí afecta a su stock. El comando no se ejecuta
automáticamente desde una petición web. Mantenerlo separado también prepara el
futuro contenedor o proceso de trabajo.

En pgAdmin se pueden revisar estados sin mostrar destinatarios ni contenido:

```sql
SELECT id, pedido_id, tipo, estado, intentos, fecha_creacion,
       fecha_intento, proximo_intento, fecha_limite, reserva_hasta,
       resultado_incierto, proveedor_id, error_codigo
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
| reintento | Fallo temporal, espera hasta proximo_intento |
| agotada | Alcanzado el máximo; requiere revisión y no se reenvía |
| revision | Ventana vencida, legado incierto u otro caso que exige revisar el proveedor |
| incierta | Estado legado; la migración 007 lo convierte en revision |

El proceso reclama una fila con bloqueo y `SKIP LOCKED` y guarda el intento
antes de contactar con Resend. Cada reclamación tiene un token y una reserva
temporal: no es una credencial del proveedor. Si otro proceso recupera la
reserva, el resultado antiguo no puede sobrescribir al nuevo propietario.
Se comprueba la reserva otra vez antes de salir a la red.

El contenido, identificador, pedido y tipo son inmutables mediante un trigger de
PostgreSQL. Una vez iniciado el envío, tampoco se puede ampliar su ventana.
Cambiar el destinatario configurado bloquea avisos anteriores dirigidos a otra
dirección; nunca los redirige. `aceptada` evita volver a enviar, pero no es una
confirmación de recepción en el buzón. `resultado_incierto=true` indica que puede
haber llegado un correo aunque no haya una respuesta confirmada localmente.

## Calendario y recuperación (#41)

La política elegida usa PostgreSQL, sin añadir Celery ni otro broker. Es una
continuación de la outbox existente y permite un proceso CLI o un contenedor
separado. Una cola externa se reconsideraría al aumentar considerablemente el
volumen o necesitar más tipos de trabajos; ahora añadiría configuración y
mantenimiento sin resolver por sí sola los duplicados en el proveedor.

Valores por defecto, configurables sin publicar secretos:

```dotenv
NOTIFICATIONS_MAX_ATTEMPTS=4
NOTIFICATIONS_RETRY_BASE_SECONDS=60
NOTIFICATIONS_LEASE_SECONDS=120
NOTIFICATIONS_POLL_SECONDS=5
```

Son cuatro intentos **incluido el primero**, no cuatro reintentos adicionales.
Las esperas son aproximadamente 60, 120 y 240 segundos, con una pequeña variación
estable por aviso para evitar que todos salgan a la vez. Nunca se reenvía antes
de `proximo_intento`. El header `Retry-After`, cuando expresa segundos, puede
alargar la espera. Si esa espera no cabe en la ventana segura, pasa a revisión.

| Resultado | Decisión |
|---|---|
| Timeout/red, 408, 5xx o éxito sin ID válido | Posible resultado incierto; reintento con la misma clave y cuerpo |
| 429 de ritmo de peticiones | Reintento respetando espera |
| 409 concurrent_idempotent_requests | Reintento con la misma clave |
| 429 daily_quota_exceeded/monthly_quota_exceeded | fallida; no se contrata un plan ni se reintenta continuamente |
| Otros 4xx, conflicto de contenido o destino no autorizado | fallida, o revision si hubo un resultado previo incierto |
| Reserva vencida | Recuperar con la misma clave, solo si quedan intentos y ventana |
| Intentos agotados o ventana vencida | Estado terminal, sin reenvío automático |

Los avisos conservan los intentos, la próxima fecha, el primer intento y el
límite en la base. Reiniciar el proceso no reinicia esos contadores. Los
enviando/incierta de la versión anterior se convierten conservadoramente a
revision al migrar; no se reenvían automáticamente.

La ventana de esta aplicación es de **23 horas desde la primera reclamación**,
con margen para la reserva antes del límite. Resend retiene la idempotencia 24
horas. No se promete entrega exactamente una vez de forma ilimitada: deben
mantenerse relojes fiables, y una suspensión extrema de un proceso después de
la última comprobación sigue siendo un límite de una API con deduplicación
temporal. Antes de recuperar manualmente un caso terminal, revisar el mensaje
en Resend y detener procesos antiguos. No cambiar ID, payload ni estado a mano
para forzar un reenvío.

Fuentes verificadas el 29 de noviembre de 2026:
[idempotencia](https://resend.com/docs/dashboard/emails/idempotency-keys),
[errores](https://resend.com/docs/api-reference/errors) y
[límites y Retry-After](https://resend.com/docs/api-reference/rate-limit).

### Aplicar la ampliación

Detener los trabajadores de correo. Ejecutar una sola vez
`database/007_reintentos_notificaciones.sql` en desarrollo después de 006 y
actualizar el código antes de arrancar trabajadores nuevos. Es una transacción
aditiva sobre la tabla técnica: conserva pedidos, clientes, importes y stock.
No ejecutar trabajadores de la versión anterior después de aplicar 007.
La API sigue sin crear ni migrar tablas al arrancar.

Para tests, `python -m app.db.prepare_tests` añade 007 cuando falta. El modelo
SQLAlchemy incluye las nuevas columnas y restricciones. Los dos scripts siguen
separados para poder instalar desde cero o ampliar una base existente.

## Archivos y lectura del código

- `database/006_notificaciones.sql`: crea la tabla técnica de avisos. La clave
  única por pedido y tipo impide guardar dos avisos del mismo evento.
- `database/007_reintentos_notificaciones.sql`: añade calendario, reservas,
  estados terminales y protección del mensaje mediante trigger.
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
  `--send`, límite de 1 a 20 por pasada y seguimiento opcional con `--watch`.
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
No se usan webhooks en esta entrega; la aceptación se obtiene por la respuesta
de la API y los resultados inciertos se revisan en el panel del proveedor.

Resultado del bloque #40: **1077 pruebas superadas** con PostgreSQL y Redis reales,
sin casos omitidos. Los 32 casos de notificaciones y evolución de esquema
pasaron, incluyendo dos trabajadores concurrentes en una base UUID aislada.
`pip check` y `git diff --check` correctos. La consulta del comando en
desarrollo mostró cero avisos pendientes sin enviar ningún mensaje.


## Ejemplo para entender un reintento

1. Se registra un pedido y se guarda su aviso como pendiente con cero intentos.
2. El trabajador toma el aviso, genera una reserva y guarda el intento número 1.
3. Resend devuelve 503. El pedido no cambia: el aviso pasa a reintento con una
   próxima fecha aproximadamente 60 segundos después.
4. Antes de esa fecha, ejecutar el comando no vuelve a enviarlo. Si se reinicia
   el proceso, la fecha y el contador siguen en PostgreSQL.
5. Al vencer la espera, un trabajador lo reclama con otra reserva, pero conserva
   la misma clave de idempotencia y el mismo cuerpo. Si se acepta, queda aceptada.
6. Si un trabajador antiguo devuelve un resultado tarde, su token ya no coincide
   con la reserva actual y no puede sobrescribir el resultado del nuevo.
7. Tras cuatro intentos, o al salir de la ventana segura, se deja de enviar y se
   requiere revisar el caso. Un resultado incierto puede significar que llegó.

Verificación del bloque #41: **1103 pruebas superadas** con PostgreSQL y Redis
reales. Los 58 casos de correo, reintentos y evolución del esquema incluyen
reinicios, dos procesos concurrentes, resultados tardíos, cuota, Retry-After,
límite de intentos, ventana y protección SQL del contenido. `pip check` y
`git diff --check` correctos. No se enviaron correos reales adicionales.
La migración 007 está aplicada localmente a desarrollo y pruebas; la consulta de
estados mostró cero avisos en desarrollo. No hay trabajador continuo arrancado.
