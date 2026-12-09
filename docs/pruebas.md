# Ejecutar las pruebas de Phrenetic

## Preparar el entorno

Abrir la terminal en la raíz de Phrenetic_Shoes y activar .venv.
Instalar las dependencias con python -m pip install -r requirements.txt.

El archivo local .env contiene la conexión de desarrollo y su contraseña.
La variable TEST_DATABASE_NAME debe tener el valor phrenetic_test.
DB_NAME debe apuntar a la base de desarrollo phrenetic_dev.
El usuario PostgreSQL necesita permiso para crear la base de pruebas y las bases temporales de los casos de instalación y actualización.

## Crear la base de pruebas

Ejecutar desde la raíz:

~~~bash
python -m app.db.prepare_tests
~~~

La orden crea phrenetic_test cuando falta. El preparador compartido aplica el esquema comercial 001 y añade usuarios (004), caducidad y MFA (008), notificaciones (006) y reintentos (007) cuando faltan. Finalmente ejecuta la actualización repetible 005. No carga los ejemplos 002. Esta preparación es exclusiva de tests; para desarrollo se sigue el orden SQL del manual de instalación. El resultado esperado es:

~~~text
phrenetic_test preparada con el esquema de aplicación, avisos y trigger de SKU.
~~~

Se puede repetir para comprobar una instalación ya preparada.
La instalación actual contiene ocho tablas. El preparador conserva las existentes, comprueba el núcleo comercial, el trigger de SKU y la estructura de usuarios, y aplica las ampliaciones que faltan. No es un comparador exhaustivo de todas las restricciones de cualquier esquema alterado manualmente; las pruebas de instalación, modelos y restricciones completan esa comprobación.

La base de pruebas empieza con el esquema. Cada caso prepara sus datos ficticios.
Los ejemplos de desarrollo de 002_datos_ejemplo.sql se usan en phrenetic_dev.

## Ejecutar pytest

~~~bash
python -m pytest app/tests -q
~~~

Pytest muestra el número de pruebas superadas. Un fallo incluye el caso y la
comprobación que necesita revisión.

Las pruebas de conexión y configuración pueden ejecutarse por separado:

~~~bash
python -m pytest app/tests/test_main.py app/tests/test_settings.py app/tests/test_connection.py -q
~~~

## Qué hace cada fixture

| Fixture | Responsabilidad |
|---|---|
| test_engine | Crea el motor dirigido a phrenetic_test y libera sus conexiones al finalizar la suite. |
| db_session | Verifica current_database, abre una transacción exterior y una sesión con savepoints, y revierte los cambios al terminar el caso. |
| client | Crea TestClient y sustituye get_db para utilizar db_session. Restaura la dependencia anterior al terminar. |

Los savepoints permiten que el código probado ejecute commit y rollback.
La transacción exterior pertenece a la fixture y se revierte al terminar.
Las secuencias de identidad pueden avanzar aunque las filas se reviertan.

## Destino y comprobaciones

app/db/testing.py comprueba que la base configurada de pruebas sea phrenetic_test
y que sea distinta de DB_NAME. La fixture comprueba también el nombre efectivo
de la base antes de entregar la sesión.

En pgAdmin, abrir Query Tool desde phrenetic_test y ejecutar:

~~~sql
SELECT current_database();

SELECT 'clientes' AS tabla, count(*) AS registros FROM clientes
UNION ALL SELECT 'productos', count(*) FROM productos
UNION ALL SELECT 'variantes', count(*) FROM variantes
UNION ALL SELECT 'pedidos', count(*) FROM pedidos
UNION ALL SELECT 'detalles_pedido', count(*) FROM detalles_pedido
UNION ALL SELECT 'usuarios', count(*) FROM usuarios;
~~~

En una base recién preparada, los recuentos permanecen a cero tras la suite.
La base de desarrollo conserva sus clientes, catálogo y existencias.

## Comprobaciones incluidas

- Arranque, Swagger y OpenAPI.
- Valores de configuración, protección de contraseña y validación del puerto.
- Creación del motor y cierre/rollback de sesiones.
- Rechazo de un destino de pruebas confundido con desarrollo.
- Aislamiento entre casos aunque se ejecute commit.
- Generación de SKU, valores por defecto y relaciones ORM con PostgreSQL.
- Sustitución de la sesión utilizada por TestClient.

La suite incluye clientes, catálogo, variantes, stock, pedidos, CSV, usuarios, Argon2id y el comando de administrador.
Las pruebas concurrentes usan conexiones independientes y datos confirmados en
phrenetic_test; sus fixtures eliminan únicamente los IDs que crearon. El resto
de los casos revierte su transacción exterior. No ejecutar suites simultáneas
contra la misma base de tests: cada ejecución necesita su destino aislado.

## Comprobar una instalación nueva

Crear un entorno virtual nuevo en una copia separada, instalar requirements.txt,
ejecutar python -m pip check y configurar las variables de conexión locales.
Después ejecutar python -m app.db.prepare_tests y python -m pytest -q.
La instalación no reutiliza el .venv de otra copia. Las credenciales no se clonan:
se completan localmente. /health y /docs comprueban el arranque; GET /productos
comprueba además el acceso a la base configurada.

## Resultado y alcance

Registrar el resultado de la ejecución utilizada para revisar la PR. El número
de pruebas aumenta al añadir historias; lo necesario es que toda la suite pase.
Los tests verifican las reglas en PostgreSQL, incluido SKU, transacciones,
concurrencia, filtros e importes históricos. El recorrido manual completo está
en [la referencia de API](api.md).

## Pruebas de usuarios y administrador

La cifra y el esquema descritos en el resultado siguiente corresponden a aquella etapa. Para la revisión actual, consultar la [verificación de entrega](verificacion-entrega.md).

- test_usuarios.py: relaciones, unicidad, roles, bajas y respuesta sin hash.
- test_usuarios_schema.py: instalación nueva, actualización sin perder ventas ni
  stock, repetición del preparador y rechazo de estructuras incompatibles.
- test_passwords.py: Argon2id, sal aleatoria, verificación y límites de entrada.
- test_admin_command.py: alta en phrenetic_test, datos inválidos, correos ocupados,
  rollback y ausencia de credenciales en la salida.

Los casos de esquema crean bases phrenetic_users_check_<identificador> en el mismo
servidor de tests. Verifican primero el destino phrenetic_test y eliminan solo la
base temporal de cada caso en finally. Las cuentas del comando se crean mediante
una sesión de prueba sustituida, no mediante la conexión de desarrollo.

La última suite local comprobada terminó con 1010 pruebas superadas, incluyendo Redis real.
Tras ejecutar las pruebas de permisos, phrenetic_test conserva las seis tablas
sin registros. Las pruebas usan esa base exclusiva y no modifican desarrollo.
El recorrido funcional de Swagger cubre las 26 operaciones publicadas, incluidas las tres de autenticación;
el comando administrador se prueba por separado y no añade un endpoint.

## Pruebas de autenticación

- test_auth_schemas.py: contraseña exacta, roles no elegibles y respuesta del token.
- test_settings.py: configuración JWT sin exponer valores, límites y lectura del entorno.
- test_tokens.py: firma, algoritmo, fechas, campos obligatorios y sujeto válido.
- test_auth.py: registro transaccional, duplicados y dos registros simultáneos.
- test_auth_login.py: tres roles, credenciales inválidas, inactivos y límite por IP.
- test_login_rate_limit.py: ventana deslizante, memoria acotada e hilos simultáneos.
- test_auth_me.py: cuenta del token, estado y rol vigentes, rechazos y Swagger.

auth_runtime sustituye get_jwt_settings con una clave ficticia y entrega un
limitador nuevo por caso HTTP. No lee la clave real de .env ni requiere un
secreto JWT en GitHub Actions. Las pruebas de funciones de token también reciben
configuración ficticia explícita. El login del recorrido usa formulario y el
token generado solo se utiliza dentro del test para consultar /auth/me.

Para revisar este bloque de pruebas:

```bash
python -m pytest app/tests -q -k "auth or token or jwt or login"
```

Consultar [la guía de autenticación](autenticacion.md) para el recorrido manual.


## Pruebas de permisos

test_permissions.py comprueba las rutas internas y de catálogo con los tres
roles, la ausencia de sesión, usuarios inactivos y cambios de rol con token
existente. Para pedidos incluye propiedad en detalle, listados, total y CSV,
rechazo de filtros ajenos, creación sin cambios de stock cuando se deniega,
y completar o cancelar exclusivamente como personal.

El fixture staff_client autentica las pruebas comerciales con una cuenta ficticia.
Las pruebas de concurrencia sustituyen explícitamente la identidad y el permiso
para aislar el comportamiento transaccional. La autorización real se verifica
con tokens de prueba en test_permissions.py.


## Caché Redis del catálogo

La suite completa con PHRENETIC_TEST_REAL_REDIS=1 se ha comprobado localmente:
945 pruebas superadas y pip check sin conflictos. Redis de pruebas se ejecuta
en el puerto 6380 con claves UUID propias, eliminadas al terminar. Se verifica
el listado con aciertos, caducidad, invalidaciones, fallos y permisos; la medida
HTTP pasa de cuatro SELECT a uno al acertar en caché, conservando autenticación.
Los casos de fallos y reloj controlado usan dobles. Sin Redis real, se omite
el caso específico de caducidad real. Ver [instrucciones y límites](cache.md).
La configuración de GitHub Actions incluye un Redis temporal para ejecutar
estos casos; su resultado remoto se verificará al publicar la pull request.


## Avisos WebSocket

La suite final de esta entrega ha terminado con 996 pruebas superadas usando
PHRENETIC_TEST_REAL_REDIS=1 y pip check sin conflictos. test_websockets.py
comprueba conexiones con los tres roles, orígenes, autenticación inicial y
caducidad durante la conexión, cambio de rol, inactivación, pedidos ajenos,
mensajes inválidos, límites, envíos lentos y limpieza de conexiones.
También verifica difusión a dos conexiones y avisos tras compras, cancelación
y finalización, así como ausencia de avisos tras rechazos o commit fallido.

En modo Redis real, las suscripciones y publicaciones pasan por el Redis
exclusivo del puerto 6380 y un canal UUID por prueba. Las sesiones ORM de
autenticación son propias y los datos pertenecen a la transacción exterior de
phrenetic_test. No se requiere activar WebSocket en el .env local para probar.

test_websocket_client.py comprueba la entrada oculta, el rechazo de tuberías,
los reintentos limitados, la recuperación por API y los registros sin tokens.
Consultar [la guía de WebSocket](websockets.md) para activar y probar manualmente.


## Interfaz y nombre del modelo

test_frontend.py verifica las rutas estáticas, cabeceras y límites de publicación.
La guía interfaz.md distingue la comprobación de navegador con API simulada de
las pruebas reales de autenticación y datos de la API.
test_usuarios_schema.py verifica la actualización repetible 005_cristianvarela.sql
sobre una base temporal con datos anteriores: conserva variantes, pedidos,
stock, precios e IDs y permite crear nuevas variantes con prefijo VAR.


La verificación final de la primera interfaz y del nombre CristianVarela terminó
con 1008 pruebas superadas y pip check sin conflictos. phrenetic_test conservó
sus seis tablas sin registros. La revisión del navegador utilizó respuestas
API simuladas y comprobó 18 escenarios; no sustituyó el contenido comercial real.

## Clientes en la interfaz — bloque inicial de #39

La regresión local terminó con 1010 pruebas superadas, Redis real habilitado y
pip check sin conflictos. La publicación estática incluye clients.js y dialogs.js.
Además se ejecutaron 14 escenarios de navegador contra una API temporal con
PostgreSQL aislado; el detalle está en [interfaz](interfaz.md#bloque-clientes-de-39).
La base phrenetic_ui_check con sufijo UUID se eliminó al terminar y se comprobó
su ausencia. Estos escenarios no escribieron datos en phrenetic_dev.

Para la revisión manual, entrar como personal, abrir Clientes y comprobar el
listado, los filtros y las páginas. Si se desea comprobar escrituras manualmente,
usar una ficha ficticia: las escrituras desde la aplicación normal sí se guardan
en la base configurada. No compartir capturas con contraseñas ni tokens.

### Ampliación: reactivación de clientes

La suite actual terminó con 1020 pruebas superadas y una omitida, usando los
sustitutos de Redis previstos por las fixtures. La comprobación exclusiva de
Redis real se omitió: Docker/Redis no estaban disponibles. El intento con Redis
real no pasó por esa falta de infraestructura; no se considera validado.
Se verificaron reactivación repetida, conservación de contacto e historial,
filtro de activos, IDs inválidos e inexistentes, permisos y recuperación de
acceso vinculado sin habilitar una cuenta de usuario desactivada por separado.
El recorrido documentado de Swagger incluye la nueva operación (27 en total).
La interacción visual del nuevo botón queda pendiente de revisión manual.

## Catálogo en la interfaz — segundo bloque de #39

Regresión local: 1021 pruebas superadas y una omitida. Se utilizaron los sustitutos
de Redis de las fixtures; no se ejecutó el caso exclusivo de Redis real.
Las 297 pruebas iniciales de frontend, modelos y variantes también pasaron.
pip check no encontró conflictos; la sintaxis JavaScript y git diff --check pasaron.

Se ejecutaron 18 escenarios en Chromium contra una API y una base PostgreSQL UUID
exclusivas, con cuentas ficticias y caché/eventos desactivados en ese servidor.
La base temporal se eliminó al terminar. phrenetic_dev no recibió esas escrituras.
El detalle está en [la guía de interfaz](interfaz.md#bloque-catálogo-de-39).

Revisión manual: entrar como personal, abrir Catálogo, filtrar por talla/color,
limpiar, cambiar página y abrir/cancelar un formulario. Para escribir manualmente,
usar datos de prueba teniendo en cuenta que la aplicación normal sí los guarda
en la base configurada. No desactivar modelos reales solo para comprobar el botón:
esta entrega no incorpora reactivación de catálogo. Probar también una cuenta
cliente para revisar que no aparecen controles de personal.

## Existencias en la interfaz — tercer bloque de #39

Suite completa local: 1022 pruebas superadas y una omitida, con los sustitutos
Redis de las fixtures. No se ejecutó el caso exclusivo de Redis real. Las 181
pruebas iniciales de frontend, variantes y concurrencia pasaron. pip check no
encontró conflictos y pasaron la sintaxis JavaScript y git diff --check.

Se completaron 19 escenarios de Chromium con una API real, cuentas ficticias y
PostgreSQL UUID aislado. Se comprobó especialmente que una escritura confirmada
por PostgreSQL, cuya respuesta se pierde, no se repite automáticamente. El caso
concurrente provoca un 409 real entre la revisión y el envío. La simulación del
corte de red no equivale a una prueba de infraestructura de red de producción.

Las bases temporales se eliminaron. Las comprobaciones no tocaron datos de phrenetic_dev.

Para revisar manualmente sin escribir: iniciar sesión como personal, buscar un
SKU desde Catálogo, consultar el stock, introducir una cantidad, pulsar Revisar
cambio y Cancelar. Confirmar sí modifica la base configurada: hacerlo únicamente
con una operación que se quiera guardar. Ver [Existencias](interfaz.md#bloque-existencias-de-39).

## Pedidos en la interfaz — cuarto bloque de #39

Regresión local final: 1024 pruebas superadas y una omitida exclusiva de Redis
real. Se usaron los sustitutos Redis de las fixtures. Las 166 pruebas iniciales
de frontend y pedidos pasaron. pip check no encontró conflictos. Sintaxis de los
módulos JavaScript y git diff --check correctos.

La publicación comprueba orders.js y los IDs únicos del HTML para impedir que
Inicio y Pedidos compartan accidentalmente controles de estado vacío.
Se completaron 25 comprobaciones Chromium con API real y PostgreSQL UUID temporal;
ver [el detalle de escenarios](interfaz.md#bloque-pedidos-de-39). Se verificaron
creación multivariante, descuentos y devoluciones, precios históricos, permisos,
CSV y fechas, conflictos reales y pérdida simulada de respuesta tras guardar.
Las bases temporales se eliminaron y no se escribieron esos pedidos en phrenetic_dev.

Revisión manual sin escrituras: entrar, filtrar, abrir detalle, descargar CSV y
abrir un borrador para descartarlo. Confirmar pedido descuenta existencias en la
base configurada. Completar y cancelar también guardan cambios: hacerlo solo
cuando se quiera registrar esa operación. La verificación de eventos en pantalla
queda para el siguiente bloque.

## Eventos en la interfaz — último bloque funcional de #39

Regresión final con PHRENETIC_TEST_REAL_REDIS=1: 1026 pruebas superadas, sin casos
omitidos. Redis de desarrollo y pruebas se ejecutó en los servicios separados
de compose.redis.yml. pip check no encontró conflictos. La comprobación inicial
de publicación y protocolo WebSocket superó 61 pruebas. Se publica live.js con
las mismas cabeceras del resto de módulos y se mantienen los IDs HTML únicos.

Se completaron 20 comprobaciones Chromium con datos ficticios: 17 con WebSocket
y PostgreSQL reales y un bus controlado en memoria para provocar desconexiones,
duplicados y cambios de permisos; tres adicionales con Redis Pub/Sub real de
pruebas y un namespace único. El detalle figura en [la guía de interfaz](interfaz.md#bloque-de-eventos-en-tiempo-real-de-39).
Las bases UUID se eliminaron al terminar. No se escribieron esos datos en
phrenetic_dev. La prueba de periodicidad controla el reloj del navegador; no
altera el reloj del servidor ni las fechas de la base de datos.

Revisión manual sin mutaciones: entrar como personal, comprobar el estado del
canal, recorrer las pantallas y cerrar sesión. Para ver actualizaciones entre
ventanas, ambas deben estar visibles; una pestaña oculta pausa el canal. Usar
solo operaciones ficticias que se quieran guardar si se prueba una escritura.

## Reactivación de catálogo

La suite completa con PostgreSQL de pruebas y Redis real superó 1049 pruebas.
Tras incorporar el logotipo original definitivo, las 19 comprobaciones HTTP de
publicación del frontend volvieron a pasar. pip check no encontró conflictos.

Los casos de reactivación verifican permisos, identificadores inválidos, 404,
idempotencia, invalidación de caché y avisos solo ante cambios. Comprueban que
modelo y variante conservan estados independientes, SKU, stock e historial.

Se completaron 11 escenarios Chromium adicionales con PostgreSQL UUID aislado y
Redis Pub/Sub real: desactivación y reactivación desde botones, cancelación sin
escritura, datos históricos intactos, actualización por eventos, permisos y menú
responsive a 320, 390, 768 y 820 px. Se verificaron Tab, Shift+Tab, Escape, retorno
del foco, cierre al navegar y al ampliar al escritorio, sin desbordamiento ni
errores JavaScript. La base temporal se eliminó; no se escribieron esos datos en
phrenetic_dev.

Verificación final desde la carpeta Phrenetic_Shoes con entorno Python 3.12.10
recreado y las versiones de requirements.txt: 1050 pruebas superadas con
PostgreSQL y Redis reales. pip check, sintaxis JavaScript y diff correctos.
Los ejecutables pytest y uvicorn funcionan desde la nueva ruta.


## Reintentos persistentes de correo (#41)

1103 pruebas superadas con PostgreSQL y Redis reales, sin omisiones.
58 casos de correo, reintentos y evolución del esquema verifican calendario,
contenido y clave constantes, reserva vigente o vencida, recuperación después
de cerrar la sesión de base de datos, trabajador antiguo frente a nuevo,
429/5xx/timeout, cuotas, intentos agotados y ventana de 23 horas. El trigger
rechaza cambios del mensaje y ampliaciones de la ventana. La migración de casos
inciertos anteriores conserva mensajes y pedidos y exige revisión.
El modo --watch se comprueba con envíos y pausas simulados, incluido Ctrl+C.
No se enviaron correos reales en este bloque. pip check y diff correctos.
Ver [operación y límites](integracion-externa.md#calendario-y-recuperación-41).

## Registro temporal y MFA: verificación local

La suite completa supera 1118 pruebas con PostgreSQL y Redis reales.
`test_mfa_expiry.py` añade 15 casos: registro por los tres roles, plazo impuesto
por servidor, conservación de cuentas permanentes, códigos incorrectos y usados,
caducidad, cinco intentos, espera entre envíos, errores SMTP, remitente y destinatario,
y rechazo por HTTP y WebSocket de sesiones no disponibles. SMTP se sustituye por
un doble: estas pruebas no acreditan la entrega real de Gmail.

En navegador se comprobaron cuatro recorridos sobre una base temporal eliminada
al terminar: acceso administrativo con código incorrecto y correcto; registro
de administrador con su propio destinatario; bloqueo al caducar; formularios
sin desbordamiento horizontal a 820, 390 y 320 píxeles. Sin excepciones JavaScript.
La comprobación manual del envío real también se ha completado: Gmail aceptó la conexión SMTP con TLS y el usuario confirmó que recibió el código y pudo entrar con su administrador existente. La cuenta conserva su permanencia. Esta evidencia manual complementa los tests con SMTP simulado; no verifica la entrega de todos los proveedores o buzones posibles.


## Ejecución Docker local (#42)

1112 pruebas superadas con PostgreSQL y Redis reales. La preparación del esquema
se comparte conservando el destino exclusivo de tests. Las pruebas nuevas
verifican secretos generados sin sobrescribir, carga y rechazo de secretos
inválidos, y negativa del comando Docker a operar sobre PostgreSQL nativo.

Un proyecto Compose UUID de copia limpia verificó construcción, instalación,
usuario no-root, rol sin administración, login y recorrido CRUD/pedidos,
eventos WebSocket, conservación tras recrear contenedores y esquema repetible.
Se comprobó la ausencia de .env, tests y scripts de datos de ejemplo en la
imagen. El trabajador opcional se ejecutó con clave ficticia y cero avisos.
No se enviaron correos reales. Los recursos exclusivos de prueba se eliminaron.
Ver [manual de Docker](docker.md). La comprobación de contenedores en Actions
permanece en #43.


### Docker y MFA integrados

La validación actual cubre 1129 casos: 1128 de la suite y la comprobación opcional
de Redis real ejecutada aparte. El recorrido Docker desde copia limpia verificó
también registro de tres horas, código administrativo, destinatario, uso único
y bloqueo al caducar, con SMTP sustituido. La persistencia y la preparación
repetida conservaron datos. El stack normal de 8013 se actualizó con 008 sin
modificar PostgreSQL nativo; no se enviaron correos reales en esta prueba Docker.

Comprobación manual posterior: el propietario creó su administrador permanente en phrenetic_container y confirmó acceso desde la interfaz de 8013 con el código recibido por correo. Esta prueba real es distinta del recorrido automatizado con SMTP simulado. No se copiaron las cuentas nativas.

## Preparación Render, Gmail API y TLS (#44)

1158 pruebas superadas con PostgreSQL y Redis de pruebas reales. Incluyen 25
casos nuevos de renovación y envío Gmail con HTTP simulado, errores y TLS en
la URL SQLAlchemy. Las credenciales OAuth son ficticias y no se envían correos.
El recorrido Docker aislado volvió a pasar, incluida persistencia y limpieza.
La plantilla Render solo declara un servicio web Free; las variables de
autorización quedan pendientes y el job periódico no se activa sin configuración.
No se han creado recursos cloud. La entrega real por Gmail API y las conexiones
con Neon y Upstash se verifican después de autorizar y configurar las cuentas.

## Comprobaciones del despliegue real (#45)

El 1 de diciembre de 2026 se verificaron HTTPS, Neon, Upstash, login MFA, CRUD,
stock, pedidos, CSV y dos conexiones WSS. El recorrido automatizado fue de API
y eventos; no una prueba visual de navegador ni una nueva ejecución de toda
la suite. Consultar [evidencias, datos de prueba y pendientes](despliegue-evidencias.md).

También se verificaron reinicios de Render sin diferencias en los datos de las
ocho tablas y un respaldo custom restaurado en una base aislada de Neon 18.7.
Se comprobaron secuencias, funciones, triggers y restricciones equivalentes.
La restauración local en PostgreSQL 18.6 falló por compatibilidad y no se da por
validada; los roles y permisos se excluyeron del respaldo de recuperación.


El 7 de diciembre se crearon y cancelaron pedidos ficticios para comprobar los
avisos de correo publicados. El pedido #4 generó dos avisos; Actions procesó
ambos y se confirmó su recepción en Gmail. El stock quedó restituido, fichas y
operadores de prueba desactivados, y los pedidos conservados como cancelados.
La programación sigue desactivada. No fue una ejecución de pruebas e2e de
navegador; la automatización y perfiles adicionales corresponden a #46.


## Preparación aislada del navegador (#46, bloque 1)

Se añadió `scripts/browser_environment.py` y la guía `e2e/README.md`.
La ejecución real comprobó HTTP, interfaz, Swagger, rechazo de acceso sin sesión,
PostgreSQL exclusivo vacío con rol limitado y Redis. Los correos reales estaban
desactivados. La limpieza y la ausencia posterior de sus contenedores, volumen
e imagen se verificaron. Siete pruebas de aislamiento y limpieza pasaron.
Este bloque no ejecuta todavía escenarios automatizados de navegador ni valida
MFA o correo de extremo a extremo. #46 permanece In progress.


## Primer recorrido automatizado de navegador (#46, bloque 2)

Playwright Python 1.65.3 con Chromium ejecutó cuatro escenarios en la instancia
Docker efímera: login de operador, catálogo filtrado por modelo/talla/color,
precio y SKU, cierre de sesión en escritorio (1366), tablet (768) y móvil (375),
y rechazo de contraseña incorrecta. Los cuatro pasaron. Los datos se preparan
por API; los pasos descritos se comprueban mediante la interfaz real.

Se inspeccionaron las capturas de escritorio y móvil; se conserva también la
de tablet. Los artefactos quedan en .docker/e2e-results, fuera de Git y sin
sesiones ni credenciales. PostgreSQL, Redis y la imagen temporal se retiraron;
la ausencia de contenedores, volumen e imagen se verificó tras terminar.

Siete pruebas de aislamiento/limpieza pasaron. Los cuatro escenarios de navegador
se omiten sin --run-e2e; la suite ordinaria no activa Docker por esta incorporación.
La instalación adicional es opcional, con versiones fijadas en e2e/requirements.txt.
Consultar e2e/README.md para los comandos. No se modificaron Render ni datos reales.

Pendientes de #46: pedidos y cancelación, roles adicionales, stock insuficiente,
paginación/CSV, dos pantallas por WebSocket, MFA y transporte de correo de pruebas.
Estos resultados no acreditan todavía el recorrido completo ni permiten cerrar #46.


## Pedidos en navegador (#46, bloque 3)

Seis escenarios Chromium pasaron, incluidos pedidos en escritorio y móvil.
Se añadieron dos veces unidades de la misma variante y se comprobó su agrupación:
dos unidades a 49,90 EUR (99,80 EUR) y tres de otra variante del mismo modelo
(149,70 EUR), total 249,50 EUR. El borrador y detalle mostraron los importes.
La creación y cancelación se hicieron por interfaz; lecturas de API comprobaron
persistencia y descuento/devolución de existencias. El catálogo confirmó el stock
restituido. Una segunda cancelación por API devolvió 409 sin duplicar la devolución.

La preparación reutiliza su sesión y el navegador respeta Retry-After si alcanza
el límite real de acceso, sin desactivarlo. La contraseña se vuelve a introducir
porque la interfaz la borra después de cada intento. Se conservan únicamente
capturas del catálogo y detalle ficticio, sin tokens ni contraseñas.
La limpieza normal y los recursos de una ejecución interrumpida se verificaron;
no se usó limpieza global de Docker. No se modificó Render ni se enviaron correos.

Siguen pendientes roles adicionales, stock insuficiente en navegador,
paginación/CSV, dos pantallas por WebSocket, MFA y receptor de correo de pruebas.


## Stock insuficiente y roles (#46, bloque 4)

Once escenarios Chromium pasaron. En escritorio y móvil se rechazó añadir una
cantidad superior al stock conocido. Después se preparó un borrador de dos
variantes válidas y se redujo el stock de la segunda por API para representar un
movimiento posterior. Confirmar desde la interfaz devolvió 409: no se creó el
pedido y no hubo descuento parcial de la primera variante. Se restauró el ajuste
manual al terminar. Las capturas muestran solo datos ficticios y el error.

Administrador y operador ven gestión interna; el cliente no ve Clientes ni
Existencias ni los controles de edición del catálogo. La API rechazó con 403
los intentos del cliente de crear productos, reponer stock, crear pedidos para
otra ficha y consultar pedidos ajenos. El cliente conserva consulta de sus
pedidos y su formulario usa su ficha automáticamente. Operador y cliente no
pueden invocar el borrado definitivo; el administrador accede a esa operación,
pero sin confirmación se rechaza con 422 y no se borra ningún registro.

El stock permaneció intacto tras los intentos sin permiso. Se verificó la
limpieza de contenedores, volumen e imagen. MFA sigue desactivado SOLO en este
entorno efímero; estos casos comprueban roles, no el doble factor. Render y los
correos reales no se han modificado. Siguen pendientes paginación/CSV, dos
pantallas WebSocket, MFA y transporte de correo de pruebas.


## Paginación, filtros y CSV (#46, bloque 5)

Trece escenarios Chromium pasaron. En escritorio y móvil se prepararon doce
pedidos de una ficha ficticia (once cancelados y uno pendiente) y un pedido
cancelado de otra ficha. Se comprobó el orden de las dos páginas, ausencia de
repetidos, navegación anterior/siguiente y cambio de diez a veinte por página.

Los filtros por cliente y estado devolvieron las coincidencias esperadas y
reiniciaron la paginación. Descargar CSV desde la segunda página de cancelados
exportó los once pedidos filtrados, no solo el visible. Se verificaron IDs,
cliente, estado, totales, orden, BOM UTF-8 y nombre con coma mediante lector CSV.
El pendiente y el pedido de la otra ficha no se incluyeron.

Un intervalo de fechas sin resultados mostró el estado vacío y produjo un CSV
solo con cabeceras. Limpiar filtros restauró la consulta general. Las descargas
y capturas quedaron en .docker/e2e-results, con datos ficticios. El pedido
pendiente de preparación se canceló al cerrar la fixture; todos los recursos
Docker exclusivos se retiraron. Render y correos reales no se modificaron.

Siguen pendientes las dos pantallas por WebSocket, MFA y el receptor de correo
de pruebas. La tarjeta #46 permanece In progress y los cambios siguen locales.


## Dos pantallas por WebSocket (#46, bloque 6)

Catorce escenarios Chromium pasaron juntos. La prueba nueva utiliza dos cuentas
de operador ficticias y dos contextos independientes: emisor de escritorio y
observador móvil. Se comprobaron conexiones autenticadas y frames recibidos con
el mismo ID de evento de stock, sin registrar frames enviados de autenticación.
El emisor confirmó reposiciones desde la interfaz; el catálogo observador se
actualizó mediante el aviso recibido, dentro de un plazo inferior al sondeo.

Con una confirmación de reposición abierta en el observador, otro cambio no
sobrescribió cantidad, resumen ni stock consultado del borrador. Apareció el aviso
de cambios pendientes. Tras descartar la confirmación, vaciar el campo y pulsar
Actualizar datos, se recuperaron las existencias vigentes. La reposición del
observador no se envió. Los cambios del emisor se revirtieron al terminar y la
limpieza de contenedores, volumen e imagen se verificó.

Se inspeccionaron capturas websocket-emisor.png y websocket-observador.png con
datos ficticios y sin credenciales. La ejecución aislada y la suite conjunta
pasaron; no se modificaron Render ni correos reales. MFA y receptor de correo
de pruebas siguen pendientes para completar #46.

## #46 · Bloque 7: correo aislado y MFA del administrador

El recorrido Chromium obliga al administrador ficticio a verificar su código:
no se concede token al introducir solo la contraseña, se rechaza un código
incorrecto, se acepta el correcto y se impide reutilizarlo. Antes de completar
MFA permanece oculta la gestión. El buzón temporal exige autorización.

La prueba de avisos registra y cancela un pedido de 49.90 EUR mediante la API.
Comprueba devolución del stock, destinatario ficticio e importe de ambos avisos.
El trabajador usa la outbox real de PostgreSQL, con un adaptador de transporte
montado solo para las pruebas. Dos pasadas no generan duplicados; la comprobación
SQL exige dos estados aceptada con un intento y un identificador de entrega.

No se cargan credenciales personales. Gmail, SMTP, OAuth y Resend externos no
se prueban en este bloque. El buzón se guarda en memoria y desaparece al retirar
el proyecto Docker exclusivo. La imagen publicada y la aplicación de Render no
se modifican. La captura se toma tras finalizar MFA y cargar el resumen, sin
códigos, tokens, contraseñas ni trazas de red. Los informes locales están en
.docker/e2e-mail-results; las instrucciones, en e2e/README.md.

Quedan pendientes la integración en Actions y la revisión de la PR para #46.

Resultado local del 8 de diciembre de 2026: 29 pruebas correctas en 212,14 s
(16 escenarios e2e y 13 protecciones del entorno). Tras añadir la comprobación
SQL de estados e intentos y esperar al resumen antes de capturar, las dos pruebas
de correo/MFA volvieron a pasar en 50,57 s. La ejecución sin --run-e2e pasó
13 protecciones y omitió 16 escenarios, sin arrancar infraestructura.
Las limpiezas de ambos entornos se confirmaron en sus informes.

## #46 · Bloque 8: ejecución en GitHub Actions preparada

El job Navegador, correo aislado y MFA se añade al workflow Contenedores, con
permisos de lectura y acciones fijadas por commit. Conserva el job Docker previo
y el workflow Tests. Se activa para PR hacia main, push a main y ejecución manual.
Instala Python 3.12.10, las herramientas e2e y Chromium con sus dependencias Linux.

La opción --e2e-output permite escribir en RUNNER_TEMP/phrenetic-browser-results,
separando standard/ y mail/. Se ejecutan 16 escenarios y 17 protecciones. El
comprobador de resultados falla si falta un informe, no se confirman las pruebas
o la limpieza, faltan escenarios mínimos o hay resultados sin superar. Sus casos
verifican éxito, informe de correo ausente, limpieza fallida y escenario omitido.

Los artefactos duran siete días y enumeran informes JSON, PNG y CSV ficticios.
No se suben secretos, .env, estados del navegador, trazas ni el buzón. La limpieza
normal ocurre al finalizar las fixtures; una cancelación forzada puede impedirla.
El workflow no cambia protecciones de ramas, fusiona PR ni despliega la tienda.

Validación estática: actionlint 1.7.12 sin errores; dependencias compatibles con
pip check. La primera ejecución real del job en Ubuntu de GitHub queda pendiente
de autorizar la publicación de la rama. Instrucciones: e2e/README.md y
ci-contenedores.md. Las comprobaciones locales se realizan en Windows.

Resultado local del 8 de diciembre de 2026: 33 pruebas correctas en 218,03 s,
usando --e2e-output. El control final confirmó 16 escenarios y limpieza correcta
en standard y mail; Docker confirmó que no quedaban sus contenedores, volúmenes
ni etiquetas de imagen temporales. Aún no se ha ejecutado este job en GitHub.


## #47 y limpieza temporal — comprobaciones del 9 de diciembre de 2026

La suite completa pasó 1197 casos en 80,74 segundos en un servidor PostgreSQL
18.6 Docker y Redis reales, ambos exclusivos del proyecto UUID. Incluye once
casos nuevos de limpieza: cuentas de personal y desafíos, permanentes y futuras,
cliente con historial, devolución única, revalidación de caducidad, reserva de
correo vigente/vencida, conflicto de stock y ciclo del proceso. La consulta CLI
sin apply y su salida de fallo se comprueban además con dobles, sin base real.

La primera preparación del ensayo no satisfacía los puertos loopback Redis y
el origen que esperan los tests existentes. Se corrigió el entorno de ejecución,
sin relajar los permisos de la aplicación. La ejecución posterior pasó completa.

Otro proyecto UUID creó phrenetic_install_check desde template0 y ejecutó 001,
002, 004, 005, 006, 007 y 008 completos, sin usar el preparador automático para
esa base. Se añadieron datos ficticios en las tablas técnicas y un pedido;
pg_dump custom y pg_restore --no-owner --no-acl --single-transaction restauraron
en phrenetic_restore_check. Las ocho tablas y sus 59 columnas, recuentos,
funciones, triggers, índices, restricciones y valores de secuencias se contrastaron.
Siete CHECK y el predicado de un índice cambiaron la forma de convertir arrays
varchar a text al pasar por pg_dump; solo esas ocho equivalencias explícitas se
normalizaron. No se ocultaron diferencias generales. El script 003 también pasó
en la base restaurada, revirtiendo sus datos de prueba. Propietarios y permisos
no se compararon al omitirse en pg_restore; deben prepararse por separado.

La API real de ese entorno registró una cuenta ficticia, se adelantó únicamente
su fecha de vencimiento para el ensayo, se comprobó 401 inmediato y después
la ausencia de la cuenta eliminada por el proceso periódico, sin invocar el
servicio de borrado manualmente. Esto comprueba el borrado en la API activa;
la programación cloud aún no está activada.

El HTML/SVG se regeneró y sus 59 campos se contrastaron con los modelos ORM.
Chromium verificó ocho entidades, controles de foco, ausencia de desbordamientos
y tarjetas sin superposición en 1440, 768 y 375 píxeles. Capturas revisadas en
.docker/diagram47. Informes locales en .docker/verification47 y
.docker/reproduction47; se verificó la limpieza de sus recursos temporales.
Estos ensayos Docker no modificaron las bases nativas ni cloud. El ensayo no prueba la recuperación
Neon 18.7 sobre PostgreSQL 18.6; esa limitación anterior sigue documentada.


## Verificación posterior de publicación — 9 de diciembre de 2026

El commit 1573197 se observó Live en Render y la interfaz muestra el aviso de
borrado temporal. Las lecturas de salud, OpenAPI y rechazo sin sesión pasaron.
La pasada manual del workflow de limpieza eliminó cuatro cuentas vencidas, sin
fallos; las cuentas permanentes se comprobaron intactas y el programador quedó
habilitado. Ver [evidencias](despliegue-evidencias.md#limpieza-temporal-publicada--9-de-diciembre-de-2026).
Después se ejecutó, con autorización, el ensayo adicional en producción: cuenta
cliente y pedido ficticios, caducidad adelantada solo para esa cuenta, 401 al
vencer y eliminación automática de cuenta/ficha/pedido/detalles/avisos. Se comprobó
stock restituido y permanentes intactas. No se creó código MFA ni se envió correo
en ese ensayo. La prueba usó expiración controlada, no una espera real de tres horas.
También se observó una ejecución schedule correcta (48256402493).
