# Zapatería PhreneticShoes

Proyecto individual de **Iván Martínez Sánchez** inspirado en proyecto grupal del Bootcamp de Inteligencia Artificial.

API de clientes, catálogo, variantes por talla y color, pedidos y existencias.
El punto de partida incluye esquema SQL, ejemplos, pruebas de restricciones y diagrama.
La aplicación responde en /health, permite gestionar clientes, registrar, actualizar y desactivar modelos, crear, consultar y desactivar variantes con SKU automático, gestionar reposiciones y ajustes de stock, crear, consultar, completar y cancelar pedidos y consultar el catálogo con filtros y paginación. Swagger describe las operaciones disponibles.

## Catálogo

- Modelos CristianVarela, WaveSound y MonicaOsmo.
- Tallas 36, 37, 38, 39 y 40.
- Colores verde, amarillo y rojo.
- Precio común a todas las variantes de un modelo, en EUR con IVA incluido.
- SKU automático con códigos VAR, WAVE, MON y colores VER, AMA, ROJ.

Los precios de ejemplo son 49,90 €, 69,90 € y 89,90 € respectivamente.
La carga contiene dos clientes ficticios, tres modelos y seis variantes.

## Instalación desde una copia nueva

Requiere Git, Python 3.12.10 de 64 bits y PostgreSQL 18.6 iniciado. El repositorio es público y puede clonarse sin invitación. Para subir cambios
se necesitan los permisos correspondientes en GitHub.

```bash
git clone https://github.com/ivanmartinezsanchez/Phrenetic_Shoes.git
cd Phrenetic_Shoes
```

Si ya tienes una copia, no volver a clonarla en la misma carpeta: actualizarla
mediante git pull --ff-only desde main con los cambios propios guardados.

## Preparar el entorno en Windows

Python 3.12.10 de 64 bits y PostgreSQL 18.6.
Desde la raíz ejecutar, en orden:

    py -3.12 -m venv .venv
    .venv/Scripts/python.exe -m pip install -r requirements.txt
    .venv/Scripts/python.exe -m pip check

En VS Code seleccionar el intérprete .venv/Scripts/python.exe.
Copiar .env.example a .env en la raíz. En Git Bash:

```bash
cp .env.example .env
source .venv/Scripts/activate
```

En PowerShell, la copia se hace con Copy-Item .env.example .env. Los comandos
con .venv/Scripts/python.exe funcionan sin activar el entorno.
Completar DB_HOST, DB_PORT, DB_NAME=phrenetic_dev, DB_USER y DB_PASSWORD en el
archivo local. TEST_DATABASE_NAME debe ser phrenetic_test. No publicar la contraseña.

En una base nueva, crear phrenetic_dev y ejecutar 001_esquema.sql, después
002_datos_ejemplo.sql si se desean ejemplos, 004_usuarios.sql y
005_cristianvarela.sql, siguiendo
[la guía PostgreSQL](database/README.md). En una base existente con las cinco tablas
comerciales ejecutar solo 004 una vez. Si usuarios ya existe, revisar su estructura
sin repetir el archivo. Para actualizar el nombre de un catálogo existente,
aplicar 005_cristianvarela.sql según la guía. Arrancar FastAPI no crea tablas
ni carga ejemplos.

El esquema completo tiene seis tablas. La ampliación no crea cuentas ni modifica
los datos comerciales. Para crear el primer administrador después de aplicar 004,
seguir [la guía de usuarios](docs/usuarios.md). El registro, el login JWT y /auth/me están implementados. Las operaciones comerciales requieren autenticación y aplican permisos por rol
y propiedad. Consulta [la matriz de permisos](docs/permisos.md).

Comprobar la conexión desde la raíz con el entorno ya preparado:

```bash
python -c "from sqlalchemy import text; from app.db.session import get_engine; c=get_engine().connect(); print(c.scalar(text('SELECT current_database()'))); c.close()"
```

Debe mostrar phrenetic_dev. /health por sí solo no comprueba PostgreSQL.

## Configurar autenticación JWT

Completar JWT_SECRET_KEY con una clave aleatoria local y JWT_ACCESS_TOKEN_MINUTES
(30 por defecto). El marcador de .env.example no es válido. Seguir
[la guía de autenticación](docs/autenticacion.md) para generar la clave sin mostrarla
ni sustituir una existente. La clave no se comparte en Git. JWTSettings es
independiente de la conexión PostgreSQL.

El registro público permite elegir cliente, operador o administrador y crea
cuentas de tres horas; solo cliente crea ficha comercial. Las cuentas anteriores
permanecen sin caducidad. GET /auth/me comprueba la sesión y el estado actual.
Con MFA activo, un administrador completa contraseña y código enviado a su correo.
Configurar Gmail y seguir el acceso web según [la guía](docs/autenticacion.md).
El botón OAuth de Swagger solo completa el acceso directo de clientes y operadores;
el administrador necesita también POST /auth/mfa/verificar desde un cliente HTTP.
POST /auth/token utiliza formulario, no JSON.

## Interfaz web

Abrir http://127.0.0.1:8011/app/ con la API arrancada. La raíz también redirige
al acceso. Iniciar sesión con el correo y contraseña de una cuenta PhreneticShoes.
La primera versión incluye Acceso, Inicio con cifras y pedidos recientes, y
Mi cuenta. El bloque Clientes de #39 permite al personal consultar, crear, editar
y desactivar o reactivar fichas. Catálogo permite consultar modelos y variantes con
filtros y páginas, y al personal crear, editar modelos y desactivar o reactivar modelos y variantes.
Existencias permite buscar variantes por SKU o ID y registrar reposiciones y
ajustes con confirmación. Pedidos permite consultar detalles, crear pedidos con
varias variantes, completar o cancelar según permisos, filtrar y descargar CSV.
La interfaz recibe avisos WebSocket, reconecta y recupera datos por API sin
sustituir formularios o borradores abiertos.

Se adapta a ordenador y móvil, sin instalar dependencias de frontend ni otro
servidor. La sesión se mantiene solo en memoria: recargar o caducar requiere
identificarse de nuevo. Ver [la guía de interfaz](docs/interfaz.md).

## Arrancar la API

Desde la raíz del proyecto, ejecutar:

    .venv/Scripts/python.exe -m uvicorn app.main:app --reload --port 8011

Mantener la terminal abierta y acceder a http://127.0.0.1:8011/docs.
Desplegar GET /health, pulsar Try it out y Execute.
El resultado esperado es HTTP 200 y {"status":"ok"}.
La descripción OpenAPI se puede consultar en http://127.0.0.1:8011/openapi.json.
Para detener el servidor, pulsar Ctrl+C en esa terminal.
El endpoint /health comprueba la respuesta de la aplicación.

## Ejecutar las pruebas

Desde la raíz del proyecto:

    .venv/Scripts/python.exe -m app.db.prepare_tests
    .venv/Scripts/python.exe -m pytest app/tests -q

La preparación crea phrenetic_test con su esquema. La suite comprueba API, configuración, conexión y aislamiento de sesiones. Consulta [la guía de pruebas](docs/pruebas.md).

## Documentación

- [Registro, login JWT y Authorize en Swagger](docs/autenticacion.md).

- [Usuarios, actualización del esquema y primer administrador](docs/usuarios.md).

- [Referencia de todas las operaciones y recorrido de Swagger](docs/api.md).

- [Gestionar, filtrar y exportar pedidos](docs/pedidos.md).

- [Gestionar variantes con SKU automático](docs/variantes.md).

- [Gestionar modelos y consultar el catálogo](docs/productos.md).

- [Gestionar clientes desde Swagger](docs/clientes.md).

- [Registro de la aplicación](docs/logging.md).

- [Guía de respuestas y errores HTTP](docs/errores-http.md).

- [Crear la base y comprobar restricciones](database/README.md).
- [Diagrama y diccionario](docs/modelo-datos/README.md).
- [Diagrama SVG](docs/modelo-datos/diagrama-zapateria.svg).
- [HTML responsive](docs/modelo-datos/modelo-zapateria.html).
- [Caché Redis opcional del catálogo](docs/cache.md).
- [Avisos WebSocket autenticados](docs/websockets.md).
- [Verificación del nivel avanzado y evidencias](docs/verificacion-avanzado.md).
- [Tecnologías y organización individual](docs/proyecto.md).
- [Enunciado de referencia](Enunciado/README.md).

Las bases independientes se llamarán phrenetic_dev y phrenetic_test.
Para crearlas en pgAdmin, seguir la guía SQL.

## Procedencia

Adaptado del trabajo del Equipo 3, Carmen, Iván, Octavio y Valentina,
en [proyect-crud-equipo3](https://github.com/carmenlareo/proyect-crud-equipo3).
El enunciado procede de [Factoria F5 Madrid](https://github.com/Factoria-F5-madrid/IA-Project-CRUD).

## Tablero individual

[Kanban de PhreneticShoes](https://github.com/users/ivanmartinezsanchez/projects/3).

## Comprobaciones iniciales

Esquema, ejemplos y ocho pruebas de restricciones comprobados en PostgreSQL 18.6 temporal. Recuentos iniciales 2/3/6/0/0/0 (incluida usuarios vacía) y SKU VAR, WAVE y MON verificados. Los datos de una base en uso cambian al practicar con la API; esos recuentos describen solo la carga inicial. Para reproducirla en otra instalación, seguir database/README.md.

Reactivación: el personal puede pulsar Reactivar en una ficha inactiva y confirmar.
Se envía POST /clientes/{id}/reactivar; conserva datos e historial y no habilita
una cuenta de usuario desactivada por separado. Con filtro de inactivos, la ficha
reactivada deja de aparecer; cambiar a Activos o Todos para consultarla.

## Correos de pedidos (pruebas)

Integración de Resend con avisos persistidos junto al pedido y envío separado.
Desactivada por defecto; esta entrega solo admite destinatario de pruebas.
Preparación, comandos y límites en [Integración externa](docs/integracion-externa.md).

## Ejecución con Docker

Stack independiente con API e interfaz, PostgreSQL, Redis y trabajador de correo
opcional, desactivado por defecto. Datos nativos y datos Docker separados.
Seguir el [manual de Docker](docs/docker.md) para construir, preparar el esquema,
crear el administrador y conservar los datos entre reinicios.

## Comprobar contenedores en integración continua

El workflow Contenedores construye y comprueba la imagen en cada PR hacia main, con datos ficticios y recursos aislados. Ver [la guía de CI Docker](docs/ci-contenedores.md).

También incluye el check **Navegador, correo aislado y MFA**: recorre la interfaz con Chromium y comprueba pedidos, permisos, CSV, WebSocket y correo simulado. No utiliza los servicios publicados ni credenciales personales. Preparación y ejecución local: [pruebas de navegador](e2e/README.md).


## Preparación de despliegue Free

Ruta elegida: Render para API/interfaz Docker, Neon para PostgreSQL y Upstash
para Redis. El código incluye Gmail API HTTPS opcional y TLS de PostgreSQL.
Las plantillas no crean recursos ni activan avisos periódicos por sí solas.
Seguir [el plan de despliegue](docs/despliegue.md) y [la autorización Gmail](docs/gmail-api.md).
