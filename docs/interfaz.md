# Interfaz web de PhreneticShoes

Para aprender a usar las pantallas, seguir el [manual por roles](manual-uso.md).
Esta guía desarrolla componentes, comportamiento y comprobaciones de la interfaz.


## Abrir la aplicación

Con el entorno del README preparado, arrancar la API desde la raíz:

```bash
python -m uvicorn app.main:app --reload --port 8011 --ws-max-size 4096
```

Abrir http://127.0.0.1:8011/app/. La raíz / redirige a /app/.
No abrir index.html con doble clic: los módulos y las llamadas a la API se sirven
por HTTP. No se necesita npm, compilación de frontend ni otro servidor para usarla.
Swagger continúa disponible en /docs y OpenAPI conserva las 29 operaciones HTTP.

Iniciar sesión con el correo y contraseña de una cuenta PhreneticShoes existente.
No es la contraseña de PostgreSQL ni el nombre de GitHub. Si no existe ninguna
cuenta, consultar [usuarios](usuarios.md) y [autenticación](autenticacion.md).

## Qué incluye esta versión

- Acceso por correo y contraseña, mostrar/ocultar contraseña y mensajes de error.
- Inicio: total de modelos accesibles, total de pedidos y tres pedidos recientes.
  El personal ve también el total de fichas de clientes. Los importes se presentan
  desde su texto decimal, sin convertirlos a coma flotante ni perder céntimos.
- Mi cuenta: nombre, correo, tipo de cuenta y hora prevista de caducidad.
- Cierre de sesión, caducidad, navegación y menú móvil.
- Estados de carga, pedidos vacíos, error parcial y botón Actualizar.

Las cifras proceden de la API, no de datos de demostración incluidos en la web.
El catálogo usa CristianVarela, WaveSound y MonicaOsmo; el nombre se obtiene
del servidor y no se duplica en el código de las pantallas.

Clientes está disponible para administradores y operadores en #clientes.
Permite consultar, crear, editar, desactivar y reactivar fichas mediante la API existente.
Catálogo está disponible para todas las cuentas autenticadas, con gestión solo
para personal. Existencias permite consultar y modificar stock al personal.
Pedidos y CSV están disponibles según permisos. Actividad de la tienda muestra
la conexión WebSocket y avisos autorizados, con recuperación de datos por API.

## Decisión técnica — 28 de noviembre de 2026

Elección acordada para #38: HTML, CSS y JavaScript nativo por módulos,
servidos mediante StaticFiles de FastAPI. Se reutilizan la API y sus permisos.

| Componente | Elección | Alternativas consideradas | Motivo, coste y mantenimiento | Reconsiderar |
|---|---|---|---|---|
| Pantallas y estado | HTML/CSS/JS por módulos | React con herramientas de compilación; plantillas Jinja | Para este alcance, permite explicar y mantener los archivos sin añadir dependencias ni proceso de compilación. React facilitaría componentes si crece la interfaz, pero añadiría configuración y dependencias. Jinja requeriría replantear cómo renderizar pantallas y gestionar el acceso con el contrato JWT actual. El coste principal de la opción elegida es mantener DOM y estado explícitamente. | Cuando crezcan las pantallas y componentes compartidos o resulte difícil mantener las interacciones. |
| Publicación | Misma aplicación/origen FastAPI | Servidor de frontend separado | Reutiliza el arranque y evita configurar CORS para esta entrega. No se contrata infraestructura adicional; el despliegue final sigue pendiente. | Si se decide separar dominios o servir recursos mediante otro alojamiento. |
| Sesión del navegador | Token solo en memoria | localStorage/sessionStorage; cookies con nueva estrategia de sesión | Recargar requiere login, a cambio de no persistir el token. Las cookies exigirían diseñar otro flujo de sesión y su protección. No se añaden endpoints de renovación. | Si se exige conservar sesión al recargar, revisar expresamente servidor y cliente antes de cambiar el almacenamiento. |

No se declara una tecnología universalmente mejor: la decisión corresponde
al tamaño actual del proyecto y al aprendizaje paso a paso. JavaScript y las
API usadas requieren un navegador moderno con módulos, fetch y dialog.

## Archivos y responsabilidades

```text
frontend/
  index.html       Estructura semántica, acceso, inicio, cuenta y menú móvil.
  css/styles.css   Colores, disposición, foco y adaptación de tamaños.
  js/api.js        fetch con tiempo límite, errores seguros y cancelación.
  js/auth.js       Login, cuenta actual, caducidad y estado en memoria.
  js/app.js        Navegación, permisos visibles, resumen y eventos de interfaz.
  js/format.js     Presentación exacta de importes decimales como euros.
  js/clients.js    Listado, filtros, páginas y formularios de clientes.
  js/catalog.js    Modelos, variantes, filtros, páginas y formularios de catálogo.
  js/stock.js      Consulta por SKU/ID, previsión, confirmación y cambios de stock.
  js/orders.js     Listado, filtros, detalle, borrador, estados y CSV de pedidos.
  js/live.js       WebSocket, reconexión, avisos y recuperación de la vista actual.
  js/dialogs.js    Recorrido de teclado contenido en los diálogos.
```

app/main.py monta exclusivamente frontend/ en /app y redirige la raíz.
No publica la raíz del repositorio. Se prueban rutas, MIME, cabeceras y que
.env, código Python y SQL no sean accesibles a través del montaje estático.
Los enlaces usan #inicio, #cuenta, #clientes, #catalogo, #existencias y #pedidos. Se reutilizan las rutas comerciales existentes.

## Llamadas a la API

| Momento | Operación | Finalidad |
|---|---|---|
| Entrar | POST /auth/token, formulario username/password | Obtener acceso temporal |
| Tras el login | GET /auth/me | Identidad y rol comprobados por el servidor |
| Inicio | GET /productos?limit=1 | Total de modelos accesibles |
| Inicio | GET /pedidos?limit=3 | Total y tres pedidos recientes según permisos |
| Inicio, solo personal | GET /clientes?limit=1 | Total de fichas |
| Recuperar foco o periódicamente | GET /auth/me | Revalidar estado y permisos |

Las llamadas usan Authorization: Bearer únicamente cuando corresponde.
El formulario usa URLSearchParams; no envía la contraseña como JSON ni en la URL.
No se envían cookies. Los errores visibles no reproducen cuerpos internos del
servidor, contraseñas ni tokens. El tiempo límite por solicitud es ocho segundos.

## Sesión, caducidad y cierre

El token vive solo en variables del módulo auth.js: no se escribe en cookies,
localStorage ni sessionStorage. La contraseña se retira del formulario al
enviar; mostrarla es una elección temporal del usuario y se restablece la
entrada oculta al enviar o salir.

expires_in programa la caducidad local. Un 401 del servidor prevalece sobre
ese temporizador: se retira la sesión y se vuelve al acceso con un aviso.
Cada minuto, mientras la página es visible, se revalida la cuenta; al recuperar
foco también se comprueba, con un mínimo de cinco segundos entre comprobaciones.
Un cambio de rol actualiza la navegación y vuelve a cargar el resumen permitido.
Ocultar opciones nunca sustituye los permisos y filtros de la API.

Cerrar sesión cancela el login y las consultas de resumen pendientes, borra el
estado de sesión y los datos visibles de la cuenta/resumen. Las respuestas
tardías no restauran la sesión. Recargar la página exige identificarse de nuevo.
No hay refresh token ni renovación automática: al caducar se vuelve a entrar.
El cierre es local a esta pestaña y no revoca el JWT del servidor ni cierra otras
pestañas; la desactivación de cuenta sí se comprueba en PostgreSQL.

## Origen, HTTPS y cabeceras

Se utilizan direcciones relativas de la misma aplicación. No se añade una
política CORS abierta ni un servidor separado. /app y sus archivos incluyen
Cache-Control: no-store, Referrer-Policy: no-referrer y nosniff.
La política CSP permite scripts/estilos propios, impide objetos y enmarcado
y limita conexiones al mismo origen. No se cargan tipografías, scripts ni
imágenes desde CDN. La ilustración del acceso es SVG propio del documento.

HTTP se usa para desarrollo en localhost. El despliegue deberá usar HTTPS en
un proxy de confianza y configurar el tratamiento de sus cabeceras; ese trabajo
pertenece a las tarjetas de nube. Si se separan orígenes, habrá que decidir una
lista CORS concreta y revisar CSP y orígenes WebSocket. Esta entrega no habilita
un acceso público ni configura TLS o un proveedor de nube.

## Accesibilidad y tamaños

Etiquetas de formulario, autocompletado, enlace de salto al contenido, foco
visible, encabezados, tabla con caption y estados de pedido también escritos
como texto. Los errores se anuncian con role=alert y reciben foco; el resumen
indica carga con aria-busy y un estado textual. No se depende solo del color.

En móvil, dialog abre el menú, contiene el recorrido Tab/Shift+Tab y permite
salir con Escape. Al cambiar de pantalla, el foco pasa a su encabezado. La tabla
dispone de una región desplazable y enfocable en pantallas estrechas. Las
transiciones se desactivan si el sistema solicita movimiento reducido.

Se han comprobado anchos de 1440, 1024, 768, 390 y 320 píxeles en Chromium,
sin desbordamiento horizontal del documento. Son pruebas de navegador y viewport,
no de dispositivos físicos. No se ha realizado una auditoría WCAG completa ni
una prueba con todos los lectores de pantalla, navegadores y niveles de zoom.

## Pruebas y evidencia de esta entrega

app/tests/test_frontend.py comprueba publicación, cabeceras, MIME, OpenAPI,
ausencia de archivos privados y que la interfaz no haga públicos los endpoints
comerciales. Se conserva la suite de autenticación, roles, caché y WebSocket.

El recorrido de navegador se ejecutó con respuestas API simuladas y cuentas
ficticias, sin escribir en la base comercial. Se comprobaron 18 escenarios:

1. Enlace de salto y acceso al formulario mediante teclado.
2. Error 401, foco y retirada de contraseña del formulario.
3. Error 429 y espera indicada.
4. Inicio de personal, resumen y sesión sin almacenamiento persistente.
5. Cinco anchos de pantalla, sin desbordamiento global.
6. Menú móvil, Tab, Escape y navegación a Mi cuenta.
7. Cierre y retirada de los datos mostrados.
8. Cliente sin opciones ni consultas de personal.
9. Recarga sin conservar la sesión.
10. Caducidad local y vuelta al acceso.
11. Pedidos vacíos y total cero.
12. Error parcial con posibilidad de reintentar.
13. Error de red durante el login.
14. Rol operador y estado de carga anunciado.
15. Nombre de cuenta interpretado como texto, sin inyección HTML.
16. Importes muy grandes sin pérdida de céntimos.
17. Shift+Tab contenido en el menú.
18. 401 al revalidar una sesión ya abierta.

No se detectaron excepciones JavaScript en el recorrido principal. Los errores
HTTP y de red simulados aparecen en la consola como parte de esos escenarios.
Las capturas de revisión contienen datos ficticios y no se publican como datos
reales de la tienda. El comportamiento real de autenticación se conserva
comprobado contra PostgreSQL en las pruebas de la API.

Para repetir la regresión desde Git Bash, con Redis de pruebas disponible:

```bash
python -m app.db.prepare_tests
PHRENETIC_TEST_REAL_REDIS=1 python -m pytest app/tests -q
```

La prueba visual se puede repetir manualmente: iniciar sesión, recorrer Inicio
y Mi cuenta con teclado, abrir/cerrar el menú en móvil, actualizar el resumen,
cerrar sesión y recargar. Las capturas o evidencias no deben incluir contraseñas
ni tokens. La automatización de navegador se revisa con Playwright CLI, sin
añadir dependencias de ejecución al frontend.

## Fuentes

- [Archivos estáticos en FastAPI](https://fastapi.tiangolo.com/tutorial/static-files/).
- [Módulos JavaScript](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide/Modules).

## Bloque Clientes de #39

Entrar con una cuenta admin u operador y elegir Clientes. Una cuenta cliente
no dispone de esta pantalla y la API conserva la autorización de personal.

1. Filtrar por todos, activos o inactivos. Elegir 10, 20 o 50 fichas por página.
   Usar primera, anterior, siguiente y última página para recorrer el listado.
2. Pulsar Nuevo cliente. Introducir nombre y correo; el teléfono es opcional.
   Guardar envía POST /clientes. El teléfono vacío se envía como null.
3. Pulsar Editar. Se consulta GET /clientes/{id} antes de abrir la edición.
   Guardar envía PUT /clientes/{id} con nombre, correo y teléfono completos.
   Vaciar el teléfono lo elimina; editar una ficha inactiva conserva su estado.
4. Pulsar Desactivar y revisar el nombre antes de confirmar DELETE /clientes/{id}.
   Cancelar no escribe cambios. La baja conserva la ficha y sus pedidos;
   una cuenta de acceso vinculada pierde acceso al quedar su cliente inactivo.

La ficha comercial no crea una cuenta de acceso. Un correo duplicado muestra
un aviso y permite corregirlo. Durante el guardado se bloquea el doble envío.
Si falla la red o llega un error de servidor durante una escritura, puede que
el servidor haya guardado: cerrar el formulario y actualizar antes de repetir.
No se reintentan escrituras automáticamente. Cerrar sesión o cancelar una
solicitud no garantiza deshacer una operación ya recibida por el servidor.

Al cambiar de pantalla o sesión se cancelan lecturas y se ignoran respuestas
anteriores. Cerrar sesión limpia los datos visibles. Los textos se insertan
mediante textContent. Los formularios usan diálogos con foco contenido y Escape.

Se verificaron 14 escenarios en Chromium contra una API y una base PostgreSQL
UUID exclusivas de esta comprobación: paginación, filtros, alta, correo duplicado,
edición, teléfono vacío, cancelación de baja, baja lógica, edición de inactivo,
fallo de lectura, resultado incierto de escritura, cinco tamaños de pantalla,
cierre durante una lectura y permisos de cliente. Los fallos de red se simularon;
las operaciones comerciales y autenticación restantes usaron el servidor real.
No hubo excepciones JavaScript. La base temporal se eliminó al terminar.

Reactivación: el personal puede pulsar Reactivar en una ficha inactiva y confirmar.
Se envía POST /clientes/{id}/reactivar; conserva datos e historial y no habilita
una cuenta de usuario desactivada por separado. Con filtro de inactivos, la ficha
reactivada deja de aparecer; cambiar a Activos o Todos para consultarla.

## Bloque Catálogo de #39

Abrir /app/ e iniciar sesión. Seleccionar Catálogo en el menú de ordenador o móvil.
El personal puede consultar todos los estados. Una cuenta cliente recibe desde
la API únicamente modelos activos con variantes activas y stock positivo.

### Consultar y filtrar

1. Introducir parte del nombre y/o seleccionar talla 36–40 y color verde,
   amarillo o rojo. Pulsar Aplicar filtros. Los filtros sobre variantes deben
   coincidir en la misma variante; las tarjetas muestran solo las coincidentes.
2. El personal dispone además de disponibilidad y estado del modelo. No disponible
   incluye variantes sin stock o inactivas y variantes de modelos inactivos.
3. Limpiar filtros restablece el formulario y vuelve a la primera página.
   Sin filtros de variante, un modelo sin variantes puede aparecer para el personal.
4. Elegir 5, 10 o 20 modelos por página y usar anterior/siguiente. La paginación
   cuenta modelos, no variantes. Actualizar catálogo recupera información de la API.

Cada tarjeta presenta nombre, marca, descripción y precio final en EUR con IVA
incluido, común a todas sus variantes. La tabla incluye SKU, talla, color, stock
actual y disponibilidad. En móvil la tabla se desplaza horizontalmente dentro
de su tarjeta. Los importes se presentan y envían como texto decimal.

### Gestionar como administrador u operador

- Nuevo modelo: nombre y precio obligatorios; marca y descripción opcionales.
  El precio admite coma o punto decimal, hasta dos decimales, mayor que cero y
  como máximo 99999999,99. La API valida de nuevo los datos. POST /productos.
- Editar modelo: primero se consulta GET /productos/{id}. Si tiene variantes,
  el nombre queda de solo lectura para conservar los SKU. PUT /productos/{id}
  sustituye nombre, precio, marca y descripción. Los campos opcionales vacíos
  se envían como null. El precio histórico de los pedidos no se modifica.
- Añadir variante: solo aparece en modelos activos. Elegir talla y color e
  introducir stock inicial entero no negativo (máximo 2147483647). POST /variantes.
  PostgreSQL genera el SKU; no se envía desde el navegador. Una combinación
  repetida produce 409. El mapa de SKU reconoce CristianVarela, WaveSound y
  MonicaOsmo. Otros nombres pueden guardarse como modelos, pero necesitan ampliar
  el mapa antes de admitir variantes; la API devuelve 409 y se explica en pantalla.
- Desactivar modelo o variante: requiere confirmación; Cancelar no escribe.
  DELETE /productos/{id} o DELETE /variantes/{id} conserva stock e historial.
  Un modelo inactivo impide comprar todas sus variantes aunque estas sigan activas.
  Para recuperar un registro, filtrar por Inactivos o Todos y pulsar Reactivar
  modelo o Reactivar variante. Confirmar envía POST /productos/{id}/reactivar o
  POST /variantes/{id}/reactivar. Cancelar no escribe. Ambas operaciones son
  idempotentes y exclusivas de administración y operaciones. Conservan datos,
  stock e historial: reactivar un modelo no reactiva sus variantes, ni reactivar
  una variante reactiva su modelo. La venta exige ambos activos y stock suficiente.
  Clientes mantiene su propia reactivación. Pedidos usa sus estados de negocio,
  sin reabrir pedidos cancelados o completados.

Las reposiciones y ajustes están disponibles en Existencias. Los avisos de stock
y catálogo recuperan datos por API cuando no hay un borrador que conservar.

### Errores, sesión y verificación

Durante el guardado se bloquea el doble envío. Un resultado incierto de escritura
no se reintenta automáticamente: cerrar y actualizar antes de repetir. Abortar
una petición no garantiza revertir una operación ya recibida por el servidor.
Al navegar o cerrar sesión se cancelan lecturas, se ignoran respuestas anteriores
y se limpian los datos al cambiar de sesión. Los nombres y descripciones se
insertan como texto. La API conserva los permisos aunque alguien manipule la web.

Se comprobaron 18 escenarios de navegador con una API real y PostgreSQL temporal:
listado y precio, nombres con HTML como texto, paginación, filtros combinados,
edición y precio inválido, alta y renombrado sin variantes, modelo sin código SKU,
alta de variante, duplicado, cancelar baja, baja de variante, baja de modelo,
filtro de inactivos, fallo de lectura y recuperación, escritura incierta,
cinco anchos de pantalla y sesión cliente. Se simularon los fallos de red; las
operaciones restantes usaron la base UUID exclusiva, eliminada al terminar.
No se detectaron excepciones JavaScript. Se conserva el alcance de accesibilidad
explicado arriba: estas comprobaciones no equivalen a una auditoría WCAG completa.

## Bloque Existencias de #39

La pantalla /app/#existencias está reservada a administradores y operadores.
Las cuentas cliente no tienen el enlace y una navegación forzada vuelve a Inicio;
la API mantiene sus controles de permisos independientemente de la pantalla.

### Consultar

1. Entrar como personal y elegir Existencias.
2. Elegir búsqueda por SKU o por ID de variante. Puede copiarse desde Catálogo.
3. Introducir el dato y pulsar Consultar variante. El SKU se normaliza a mayúsculas;
   un ID debe ser entero positivo dentro del rango BIGINT de PostgreSQL.
4. Se consultan GET /variantes/sku/{sku} o GET /variantes/{id}, y después
   GET /productos/{producto_id} para mostrar nombre y estado del modelo.
5. Revisar SKU, talla, color, estado y unidades consultadas. Actualizar stock
   recupera el valor actual. Los datos mostrados pueden cambiar por otras operaciones.

### Reponer y ajustar

- Reposición añade unidades: entero positivo hasta 2147483647.
- Ajuste expresa una diferencia con signo, distinta de cero, entre -2147483647
  y 2147483647. Si hay 5 unidades y se cuentan 3, introducir -2; no introducir 3.
- La previsión debe quedar entre 0 y 2147483647. El navegador bloquea resultados
  fuera de rango, pero el servidor vuelve a comprobarlo bajo bloqueo de fila.
- Pulsar Revisar cambio vuelve a consultar el stock y abre una confirmación con
  SKU, cantidad y resultado previsto. Cancelar o Escape no registra el cambio.
- Confirmar envía POST /variantes/{id}/reposiciones o /ajustes con un único campo
  JSON: cantidad. La confirmación muestra el stock devuelto por el servidor y
  vacía la cantidad para evitar repetirla por accidente.
- También se puede corregir stock de registros inactivos. No se reactiva el modelo
  ni la variante, no se cambian precios y se conservan pedidos anteriores.

La API reutilizada bloquea la fila con SELECT FOR UPDATE, calcula sobre el stock
vigente y confirma la transacción. Si otra operación cambia el stock entre la
previsión y la confirmación, el resultado puede variar o producir un conflicto 409.
La pantalla exige cerrar la confirmación y recalcular antes de otro intento.

### Respuestas perdidas y límites

Cada envío válido vuelve a aplicar su cantidad: estas operaciones no son
idempotentes. Mientras se guarda se bloquea el doble clic. No hay reintentos
automáticos. Si falla la conexión o el servidor devuelve un resultado incierto,
se deshabilita confirmar y se pide cerrar y consultar de nuevo el stock.
No repetir automáticamente tras recuperar la conexión. Como todavía no hay
historial de movimientos ni claves de idempotencia, el stock actual puede no
permitir atribuir un cambio cuando otras personas han realizado operaciones.

Cambiar de pantalla o cerrar sesión cancela las solicitudes del navegador;
esto no revierte una escritura que el servidor ya haya recibido. Las respuestas
antiguas no restauran fichas ni sesiones anteriores. Los nombres se muestran
como texto. Los avisos automáticos respetan borradores de ajustes pendientes.

### Comprobaciones

Se ejecutaron 19 escenarios de navegador contra PostgreSQL temporal: búsquedas
por SKU/ID, cancelación, reposición, ajustes de ambos signos, cero/decimales,
reposición negativa, resultado negativo o superior al máximo, conflicto concurrente,
respuesta perdida después de guardar, doble clic, stock de variante inactiva,
IDs inválidos e inexistentes, fallo de lectura, cinco tamaños/teclado, operador
y cliente con navegación forzada. Cero excepciones JavaScript. Los fallos de red
se simularon y el conflicto se provocó con una escritura concurrente real.
Las bases UUID de ambos recorridos se eliminaron; no se escribieron esos datos
en phrenetic_dev. La suite completa pasó con sustitutos de Redis: 1022 pruebas
superadas y una omitida exclusiva de Redis real.

## Bloque Pedidos de #39

Abrir /app/, identificarse y seleccionar Pedidos. Todas las cuentas pueden
consultar, crear y exportar dentro de su ámbito. Las cuentas cliente usan su
cliente_id autenticado y solo ven sus pedidos. Completar y cancelar requiere
admin u operador, tanto en la interfaz como en la API.

### Listado, filtros, detalle y CSV

Los pedidos se ordenan por fecha e ID descendentes. Elegir 10, 20 o 50 por página.
El personal puede filtrar por ID de cliente; todas las cuentas, por estado y
fechas. Las fechas del formulario se interpretan en la zona local del navegador
y se convierten a ISO UTC antes de enviarse. Los extremos incluyen la hora
indicada; Hasta a las 00:00 no incluye el resto de ese día. Se rechaza un rango
invertido. Pulsar Aplicar filtros para actualizar; Limpiar filtros los restablece.

Actualizar y Descargar CSV usan los filtros ya aplicados. Cambiar campos sin
pulsar Aplicar no cambia su consulta. El CSV contiene todas las coincidencias,
sin paginación, y se descarga autenticado mediante fetch y un objeto Blob;
no se coloca el token en la URL. El archivo temporal del navegador se libera
con URL.revokeObjectURL. La API protege frente a fórmulas en nombres exportados.

Ver #ID o Consultar pedido por ID abre el detalle: cliente, fecha, estado,
SKU, unidades, precio unitario histórico, subtotal y total en EUR con IVA incluido.
La consulta respeta los permisos aunque se introduzca manualmente un ID ajeno.
Un cliente recibe 404 para pedidos que no le pertenecen. Cambiar el precio actual
del catálogo no modifica los importes históricos de pedidos anteriores.

### Crear un pedido

1. Pulsar Nuevo pedido. Como personal, copiar un ID desde Clientes y pulsar
   Comprobar cliente; debe estar activo. Como cliente, se fija la ficha propia
   automáticamente y no se consulta el listado privado de clientes.
2. Copiar un SKU desde Catálogo, indicar unidades enteras positivas y pulsar
   Añadir línea. Se consultan variante y modelo para estimar disponibilidad y precio.
3. Repetir para otras variantes. Repetir el mismo SKU suma unidades en una sola
   línea y revisa la cantidad agrupada. Quitar elimina esa línea del borrador.
   Se admite un máximo de 1000 variantes y de 2147483647 unidades por variante,
   sujeto al stock. Las cantidades cero, negativas o decimales se rechazan.
4. Revisar subtotales y total estimado. Se calculan con céntimos enteros BigInt,
   sin convertir precios a Number. Esta estimación puede cambiar antes de confirmar.
5. Confirmar pedido envía solo cliente_id y lineas con variante_id y cantidad.
   No se envían precios, descuentos ni totales. La API bloquea filas, valida
   catálogo y cliente, toma los precios vigentes, crea pedido/detalles y descuenta
   stock en una transacción. Un conflicto 409 no deja un pedido parcial.
6. El aviso de éxito muestra el ID y total definitivo. Los filtros pueden
   ocultar el nuevo pedido; usar su ID para abrir el detalle. El borrador se vacía.
   Descartar borrador o Escape antes de guardar no crea pedido ni descuenta stock.

No se incorpora edición de líneas de pedidos ya creados en este bloque.

### Completar y cancelar

El personal ve estas acciones únicamente en pedidos pendientes. Antes de abrir
la confirmación se recupera el estado actual mediante GET /pedidos/{id}.
Completar cambia a completado sin volver a descontar unidades. Cancelar cambia
a cancelado y devuelve todas las unidades, conservando detalles e importes.
La confirmación explica el efecto; Volver sin cambios no escribe. Si otra persona
cambia el estado mientras se confirma, la API devuelve 409 y se exige actualizar.
No se puede cancelar un completado ni repetir una transición terminada.

### Sesión y fallos de conexión

Los controles se bloquean durante consultas del borrador y escrituras para evitar
peticiones duplicadas. No se reintentan escrituras automáticamente: cada POST
válido de creación genera otro pedido. Si se pierde la respuesta, se deshabilita
confirmar y se pide cerrar y consultar pedidos recientes o el estado actual antes
de decidir repetir. Cerrar sesión o abortar no deshace una escritura ya recibida.

Al cerrar sesión se retiran las filas y datos de los formularios; se cancelan
lecturas, exportaciones y solicitudes del navegador. Las respuestas antiguas
se descartan. Los nombres se insertan como texto. Los controles de interfaz no
sustituyen autorización, validación ni transacciones de la API.

### Comprobaciones y alcance

Se completaron 25 comprobaciones de Chromium contra API real y PostgreSQL temporal:
listado/páginas, filtros por estado y cliente, rango de fechas, CSV autenticado,
borrador y agrupación, descarte, entradas inválidas, alta multivariante, descuento,
precios históricos, confirmaciones, devolución de stock, completar sin descuento
doble, conflicto de estado, respuesta perdida tras crear, error de listado,
cinco tamaños/teclado, operador, cliente y aislamiento de pedidos, creación propia,
CSV propio, conflicto de stock al confirmar sin pedido parcial, doble clic sin
precios enviados, filtros aplicados frente a campos pendientes y fecha sin resultados.

Las escrituras se ejecutaron en bases UUID exclusivas que se eliminaron al terminar.
No se modificaron pedidos de phrenetic_dev. Los cortes de red se simularon y los
conflictos se provocaron con operaciones reales. No se detectaron excepciones
JavaScript en el recorrido principal. La suite local pasó con 1024 pruebas y una
omitida de Redis real; se usaron los sustitutos previstos. La recepción WebSocket y la reconexión se describen en el siguiente apartado.

## Bloque de eventos en tiempo real de #39

Actividad de la tienda aparece tras iniciar sesión. Muestra el estado del canal
y hasta cinco avisos autorizados. El WebSocket no modifica datos ni confirma
compras: los precios, stock y estados actuales siempre proceden de la API.

### Conexión y recuperación

live.js abre /ws/eventos en el mismo origen, usando ws para HTTP local y wss
para HTTPS. Envía el token de la sesión como primer mensaje de autenticación;
no lo guarda en disco ni lo incluye en la URL. Espera conexion.lista antes de
tratar la conexión como lista y solicita recuperar la vista actual por API.

Los eventos de catálogo, stock y pedidos se validan y deduplican por ID; se
recuerdan hasta 500 IDs por sesión. Solo se muestran textos de tipo e identificador,
no mensajes HTML del servidor. Los cambios cercanos se agrupan durante 500 ms
antes de consultar. No se reconstruye stock sumando avisos: pueden perderse,
duplicarse o llegar desordenados. Los clientes no reciben stock interno ni
pedidos ajenos; el servidor aplica esas reglas también en HTTP.

Ante un cierre recuperable se hacen hasta seis intentos consecutivos, con
esperas de 1, 2, 4, 8 y 16 segundos más una pequeña variación aleatoria. Tras
agotarlos aparece Reintentar conexión y continúa la recuperación periódica por
API. La conexión y autenticación tienen un límite de ocho segundos. Se envía
ping cada 20 segundos y se cierra para reintentar si no se recibe respuesta
reciente. Los códigos 1008 y 1009 detienen los reintentos automáticos y provocan
una comprobación de sesión; si esta sigue válida se muestra un aviso para revisar
la configuración y se permite reintentar manualmente. Un 401 cierra la sesión.

La vista actual se vuelve a consultar cada 60 segundos mientras la pestaña está
visible, y al recuperar foco si ha pasado el intervalo mínimo. Esto sirve también
cuando se pierde un aviso sin desconexión visible. Si la pestaña queda oculta,
se cierra el canal y se pausa la recuperación; al volver se recupera estado y
se reconecta. Sin red aparece un aviso; al restablecerse se recupera y reconecta.
Cerrar sesión elimina conexión, temporizadores, avisos y solicitudes anteriores.

### Formularios y datos pendientes

No se sustituyen vistas automáticamente con un diálogo abierto. Catálogo tampoco
aplica filtros editados pero todavía no enviados. Existencias conserva la cantidad
sin confirmar y no recupera mientras se está editando su formulario. Pedidos
conserva las líneas y el total estimado del borrador; el servidor seguirá fijando
el total definitivo al confirmar. Los detalles abiertos se conservan igualmente.

Cuando no puede actualizarse aparece Hay cambios pendientes. Cerrar el formulario
o terminar/descartar el borrador y pulsar Actualizar datos. Esto solo consulta;
no repite reposiciones, ajustes ni pedidos. También puede usarse la actualización
propia de cada pantalla. El indicador Conectado describe el canal, no certifica
que una consulta HTTP haya terminado correctamente: cada vista muestra sus errores.
La caché de catálogo conserva los límites descritos en cache.md.

### Preparación local y revisión

Arrancar los dos servicios locales de compose.redis.yml si se necesitan desarrollo
y pruebas. Para los avisos de desarrollo, Redis debe responder en el puerto 6379.
Configurar WS_ENABLED=true y WS_ALLOWED_ORIGINS con el origen exacto de la web,
según [la guía WebSocket](websockets.md), y reiniciar la API tras cambiar .env.
Esta entrega no modifica automáticamente las credenciales ni los orígenes de .env.

Para revisar sin escrituras: entrar en /app/, comprobar Tiempo real conectado,
recorrer las pantallas y cerrar sesión. Una demostración entre ventanas puede
usar dos ventanas visibles con sesiones separadas y una operación ficticia que
se quiera guardar. Al confirmar una operación desde la aplicación normal sí se
modifica la base configurada. No hacer cambios en productos reales solo para
provocar un aviso. Con el canal desactivado o Redis caído, las consultas y
operaciones HTTP siguen disponibles; no se garantiza actualización instantánea.

### Evidencia

Suite local completa con Redis real: 1026 pruebas superadas, sin omisiones, y
pip check sin conflictos. Se realizaron 20 comprobaciones de navegador: 17 con
WebSocket real y bus controlado en memoria, y tres con Redis Pub/Sub real en un
canal exclusivo del entorno temporal. Incluyen autenticación sin token en URL,
recuperación de catálogo, formularios y filtros conservados, borrador de pedido,
ajuste pendiente, recuperación periódica con reloj controlado, cinco tamaños,
limpieza de sesión, deduplicación, caída del bus, cambio perdido y reconexión,
permisos de cliente, ámbito HTTP, cierre de sesión, pérdida/restauración de red
y revocación de cuenta. Las tres comprobaciones de Redis real cubren catálogo,
reposiciones y pedidos desde commit hasta actualización de la vista.

No se detectaron excepciones JavaScript en los recorridos principales. Las
escrituras se hicieron en bases PostgreSQL UUID exclusivas, eliminadas después;
no se utilizaron los datos comerciales de phrenetic_dev. Redis real de navegador
usó el puerto de pruebas 6380 y un canal único. El bus controlado se utilizó solo
para provocar fallos y duplicados sin interrumpir Redis de desarrollo.

## Registro temporal y doble factor de administrador

El acceso incluye **Crear una cuenta de 3 horas**, con nombre, correo, teléfono
opcional, rol y contraseña repetida. Se permite elegir cliente, operador o admin.
El plazo empieza al registrarse; al vencer se bloquea el acceso y la limpieza
elimina la cuenta temporal y sus datos vinculados. Los datos compartidos se conservan.
Las cuentas existentes siguen permanentes. Mi cuenta muestra esa diferencia.

Con MFA activo, después de la contraseña de administrador aparece un formulario
de seis dígitos. El destinatario es el correo registrado en esa cuenta. Solo
después de verificarlo se guarda la sesión en memoria. Volver al acceso descarta
el desafío del navegador. No se guardan claves, códigos o JWT en Web Storage.
Los formularios se adaptan a móvil y tablet y mantienen el estilo PhreneticShoes.
Configuración y recorrido: [autenticación](autenticacion.md).


La frecuencia y el alcance del borrado se explican en [Limpieza temporal](limpieza-temporales.md).
