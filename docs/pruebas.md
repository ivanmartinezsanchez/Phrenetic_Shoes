# Ejecutar las pruebas de Phrenetic

## Preparar el entorno

Abrir la terminal en la raíz de Zapateria_Phrenetic y activar .venv.
Instalar las dependencias con python -m pip install -r requirements.txt.

El archivo local .env contiene la conexión de desarrollo y su contraseña.
La variable TEST_DATABASE_NAME debe tener el valor phrenetic_test.
DB_NAME debe apuntar a la base de desarrollo phrenetic_dev.
El usuario PostgreSQL necesita permiso para crear la base de pruebas en su primer arranque.

## Crear la base de pruebas

Ejecutar desde la raíz:

~~~bash
python -m app.db.prepare_tests
~~~

La orden crea phrenetic_test cuando falta y aplica database/001_esquema.sql
a su esquema vacío. El resultado esperado es:

~~~text
phrenetic_test preparada con sus cinco tablas y el trigger de SKU.
~~~

Se puede repetir para comprobar una instalación ya preparada.
La orden conserva las tablas existentes y revisa que estén las cinco entidades
y el trigger de SKU. Un esquema incompleto produce un error para su revisión.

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
UNION ALL SELECT 'detalles_pedido', count(*) FROM detalles_pedido;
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

La suite ya incluye clientes, catálogo, variantes, stock, pedidos y CSV.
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

## Verificación de instalación realizada

Se verificó una copia separada del repositorio con un entorno virtual nuevo de
Python 3.12.10. La copia no incluía .venv ni .env del proyecto original.
La instalación de requirements.txt terminó correctamente y pip check devolvió
No broken requirements found.

Se proporcionaron las variables locales solo al proceso de verificación, sin
guardar ni mostrar contraseñas en la copia. Con el servidor PostgreSQL local ya
disponible se ejecutó prepare_tests sobre phrenetic_test y pasaron 564 pruebas.
También respondieron /health, /docs, /openapi.json y GET /productos.

El recorrido test_documented_workflow.py usa los ejemplos de OpenAPI, sustituye
los IDs por los generados y comprueba las 23 operaciones publicadas. Sus datos
se revierten mediante la fixture de tests. La comprobación de copia limpia usa
las bases locales ya disponibles: no implica reinstalar el servidor PostgreSQL
ni reinicializar phrenetic_dev. Para crear una base nueva, seguir database/README.md.
