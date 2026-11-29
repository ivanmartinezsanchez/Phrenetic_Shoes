# Interfaz web de Phrenetic

## Abrir la aplicación

Con el entorno del README preparado, arrancar la API desde la raíz:

```bash
python -m uvicorn app.main:app --reload --port 8011 --ws-max-size 4096
```

Abrir http://127.0.0.1:8011/app/. La raíz / redirige a /app/.
No abrir index.html con doble clic: los módulos y las llamadas a la API se sirven
por HTTP. No se necesita npm, compilación de frontend ni otro servidor para usarla.
Swagger continúa disponible en /docs y OpenAPI conserva las 27 operaciones HTTP.

Iniciar sesión con el correo y contraseña de una cuenta Phrenetic existente.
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
Catálogo, Existencias y Pedidos siguen como próximos; sus pantallas, CSV y
recepción de WebSocket corresponden a los siguientes bloques de #39.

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
  js/dialogs.js    Recorrido de teclado contenido en los diálogos.
```

app/main.py monta exclusivamente frontend/ en /app y redirige la raíz.
No publica la raíz del repositorio. Se prueban rutas, MIME, cabeceras y que
.env, código Python y SQL no sean accesibles a través del montaje estático.
Los enlaces usan #inicio, #cuenta y #clientes. Se reutilizan las rutas comerciales existentes.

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
