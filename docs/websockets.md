# Actualizaciones por WebSocket

## Para qué sirve

El canal /ws/eventos entrega avisos temporales de stock, catálogo y pedidos.
No sustituye los endpoints HTTP ni confirma una compra: PostgreSQL sigue
guardando y validando los datos. Swagger no permite abrir este canal y no lo
incluye entre las 27 operaciones HTTP de OpenAPI.

| Aviso | Operación confirmada | Destinatarios |
|---|---|---|
| stock.actualizado | Alta de variante, reposición, ajuste, pedido o cancelación | admin y operador |
| catalogo.actualizado | Alta/cambio/baja de producto o variante, o cambio de stock | Todas las cuentas autenticadas y activas |
| pedido.creado | Alta de pedido | Personal y cliente propietario |
| pedido.estado_actualizado | Completar o cancelar | Personal y cliente propietario |

El aviso de catálogo no contiene productos ni información interna. Indica que
debe consultarse GET /productos, que vuelve a aplicar permisos y filtros.
El aviso de pedido solo contiene su ID y estado; nunca datos de otros clientes.
Todos llevan id aleatorio y fecha UTC para reconocer duplicados. Estos campos
no constituyen un cursor de recuperación ni garantizan orden global.

## Configuración

WS_ENABLED=false por defecto. Para habilitar, arrancar Redis y configurar .env:

```dotenv
WS_ENABLED=true
WS_ALLOWED_ORIGINS=["http://127.0.0.1:8011","http://localhost:8011"]
WS_AUTH_TIMEOUT_SECONDS=5
WS_RECHECK_SECONDS=5
WS_SEND_TIMEOUT_SECONDS=1
WS_MAX_CONNECTIONS=64
```

Reiniciar Uvicorn tras cambiar .env. Estos avisos necesitan Redis aunque la
caché del catálogo esté desactivada. Reutilizan CACHE_REDIS_URL y CACHE_NAMESPACE
en el canal <namespace>:events:v1. Procesos que compartan catálogo deben usar
la misma configuración; entornos y bases distintas necesitan prefijos distintos.

El límite de conexiones es por proceso. Cada conexión tiene una suscripción
Redis propia y comprueba la cuenta en sesiones PostgreSQL breves, sin mantener
una sesión ORM abierta durante toda la conexión. El pool de publicación se
comparte dentro del proceso y se cierra al apagar la aplicación.

Para limitar también el tamaño de mensajes antes de entregarlos a la aplicación:

```bash
python -m uvicorn app.main:app --reload --port 8011 --ws-max-size 4096
```

La aplicación comprueba además un máximo de 4096 bytes por mensaje.
La configuración local de Redis no es una configuración de producción.
En despliegue deben configurarse orígenes HTTPS exactos, wss, acceso Redis
restringido y los límites del proxy y de conexiones según capacidad medida.

## Autenticación y permisos

La conexión exige un Origin incluido exactamente en WS_ALLOWED_ORIGINS.
No se permiten comodines, origen null, ausencia de origen ni parámetros en la
URL. Un cliente de terminal debe enviar Origin explícitamente. Origin protege
frente a páginas no autorizadas en navegadores, pero no sustituye la identidad:
un cliente ajeno al navegador puede escribir su propio encabezado.

Conectar a ws://127.0.0.1:8011/ws/eventos y enviar como primer mensaje:

```json
{"tipo":"autenticar","token":"TOKEN_DE_ACCESO"}
```

TOKEN_DE_ACCESO es un marcador, no una credencial funcional. Usar el token
obtenido en POST /auth/token. No colocarlo en URL, argumentos de terminal,
capturas ni archivos. El servidor no lo devuelve en eventos ni lo registra.
Debe llegar durante los primeros cinco segundos. Mensajes binarios, credenciales
inválidas o mensajes adicionales no permitidos cierran la conexión.

El servidor valida JWT, caducidad, cuenta activa y ficha comercial activa para
clientes. Consulta de nuevo la cuenta antes de entregar cada evento, al recibir
un ping y periódicamente (cinco segundos por defecto). Cambiar rol, vínculo o
estado de la cuenta cierra la conexión y exige autenticación nueva.

El cliente solo puede enviar {"tipo":"ping"}; el servidor contesta
{"tipo":"pong"}. No se permiten publicaciones, suscripciones a pedidos
arbitrarios ni cambios de datos por WebSocket.

Cuando Redis confirma la suscripción, el servidor envía:

```json
{"tipo":"conexion.lista","recuperar_estado":true}
```

Ejemplo de aviso de pedido permitido:

```json
{"id":"0123456789abcdef0123456789abcdef","fecha":"2026-11-28T15:00:00+00:00","tipo":"pedido.estado_actualizado","pedido_id":12,"estado":"completado"}
```

El cliente_id del propietario se usa internamente para enrutar el aviso en Redis,
pero no se envía al navegador. El servidor vuelve a comprobar la identidad
actual antes de autorizar ese aviso.

## Confirmación, desconexiones y recuperación

Solo se publica después de session.commit(). Un error de validación, stock
insuficiente o commit fallido no publica eventos. Si falla la publicación tras
confirmar PostgreSQL, se registra un aviso genérico y se conserva el resultado
correcto de la operación HTTP: no hay que repetir una compra por un aviso perdido.

Redis Pub/Sub comparte eventos entre procesos sin depender de una lista local.
Su entrega es temporal, sin historial ni garantía de recepción. Puede perderse
un aviso al desconectar, reiniciar, caer Redis o fallar el proceso entre commit
y publicación. No hay outbox transaccional ni reproducción de eventos. Para
garantizar entrega habría que añadir un registro persistente desde PostgreSQL.

Al reconectar y recibir conexion.lista, consultar GET /productos y GET /pedidos
con los filtros de la pantalla. Tras un aviso de pedido, consultar su detalle.
Usar la respuesta de la API como estado actual; no reconstruir stock sumando
avisos, porque pueden perderse o llegar desordenados. La caché del catálogo
mantiene los límites de caducidad documentados en cache.md.

Un cliente debe tolerar avisos repetidos y consultas repetidas, reintentar con
espera creciente (1, 2, 4, 8, 16 y hasta 30 segundos) y variación aleatoria,
y detener la reconexión automática si la sesión es rechazada. Mantener una
actualización periódica por HTTP cuando se necesite detectar avisos perdidos
incluso sin desconexión visible. Los envíos lentos tienen un límite de tiempo;
las conexiones cerradas liberan contador y suscripción.

| Código de cierre | Significado |
|---|---|
| 1008 | Origen, URL, sesión o mensaje no permitido; autenticar/corregir antes de repetir |
| 1009 | Mensaje demasiado grande |
| 1011 | Error de consulta a PostgreSQL; recuperar estado por HTTP |
| 1013 | Redis no disponible, límite de conexiones o envío demasiado lento; reintentar con espera |

Si se rechaza antes de aceptar el WebSocket, un navegador puede mostrar un error
de handshake HTTP en lugar del código de cierre. No implica que se haya autenticado.

## Prueba manual sin interfaz web

1. Activar WS_ENABLED, arrancar Redis y reiniciar la API.
2. En Swagger, ejecutar POST /auth/token con una cuenta de prueba propia.
3. Abrir otra terminal en el proyecto, con .venv activo.
4. Ejecutar `python -m app.commands.escuchar_eventos`.
5. Pegar el token en la entrada oculta. No se guarda en disco ni se pasa por argumentos.
6. Comprobar conexión y las consultas HTTP de recuperación de catálogo y pedidos.
7. Como personal, cambiar stock de una variante ficticia desde Swagger. La terminal
   debe mostrar stock.actualizado y catalogo.actualizado. Cada cambio persiste:
   anotar el stock inicial y no repetir peticiones automáticamente.
8. Con una cuenta cliente, comprobar que no llegan avisos de stock interno ni
   pedidos ajenos; sí un aviso de catálogo y los de pedidos propios.
9. Ctrl+C termina la herramienta y cierra el socket.

El cliente de demostración usa únicamente la API local en 127.0.0.1:8011,
reconecta como máximo seis veces y vuelve a consultar la API al conectar y
recibir avisos de catálogo o pedidos. Una sesión rechazada exige un token nuevo.
No es una interfaz de producción ni almacena el token. No configura actualización
periódica sin eventos: la interfaz futura deberá hacerlo si necesita esa garantía.

## Pruebas automatizadas

```bash
python -m pytest app/tests/test_websockets.py -q
PHRENETIC_TEST_REAL_REDIS=1 python -m pytest app/tests/test_websockets.py -q
```

La segunda forma, en Git Bash, utiliza Redis exclusivo 127.0.0.1:6380 con canal
UUID por caso. Las cuentas y operaciones van a phrenetic_test y se revierten.
Se comprueban orígenes, autenticación, caducidad, estados de cuenta, dos clientes,
aislamiento, desconexiones, mensajes, límites, fallos y ausencia de eventos tras
rechazos/commit fallido. Las sesiones de autenticación de los tests son propias
y se vinculan a la transacción exterior de pruebas. Se prueban dos suscripciones
reales; todavía no se ha realizado una prueba de carga de varios workers.

## Fuentes

- [WebSocket en FastAPI](https://fastapi.tiangolo.com/advanced/websockets/).
- [Pub/Sub en redis-py](https://redis.readthedocs.io/en/latest/examples/pubsub_examples.html).
- [Redis asyncio](https://redis.readthedocs.io/en/stable/examples/asyncio_examples.html).

## Cliente web integrado

La aplicación /app/ implementa este protocolo en frontend/js/live.js. Muestra
estado de conexión y últimos avisos, recupera la vista actual por HTTP y conserva
formularios abiertos, filtros pendientes y borradores. Consultar [la guía de
interfaz](interfaz.md#bloque-de-eventos-en-tiempo-real-de-39) para reconexión,
recuperación periódica, suspensión de pestañas ocultas y comprobaciones.
