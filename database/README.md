# Base de datos de la zapatería

## Requisitos y archivos

- PostgreSQL 18 y pgAdmin o el cliente `psql`.
- `001_esquema.sql`: cinco tablas, relaciones, restricciones, índices y SKU automático.
- `002_datos_ejemplo.sql`: dos clientes ficticios, tres modelos y seis variantes.
- `003_pruebas_restricciones.sql`: pruebas repetibles sobre los datos iniciales; revierte sus inserciones y actualizaciones.
- `004_usuarios.sql`: ampliación incremental que añade cuentas y su relación con clientes, sin crear usuarios iniciales.
- `005_cristianvarela.sql`: actualización repetible del nombre del modelo y del mapa SKU; conserva el prefijo VAR y los registros existentes.

El modelo y su diccionario están en [docs/modelo-datos](../docs/modelo-datos/README.md). 001 y 002 son de inicialización y se ejecutan una sola vez en una base vacía. 004 es una ampliación incremental: se aplica una vez después de 001, también sobre una base con datos. 003 solo comprueba restricciones y revierte sus datos de prueba. No contienen `DROP` ni deben usarse para reinicializar una base con trabajo previo.

## Crear el entorno local con pgAdmin

Este recorrido es para una base nueva. Si ya tienes las cinco tablas con datos,
utiliza la sección «Actualizar una base existente» y conserva su contenido.

1. Conectar al servidor local con el usuario de desarrollo.
2. En Databases, seleccionar Create → Database y crear `phrenetic_dev`. Si ya existe, comprobar su contenido; no borrarla ni volver a cargar los ejemplos.
3. Seleccionar esa base y abrir Tools → Query Tool. Verificar el nombre de la base en la conexión.
4. Abrir `001_esquema.sql` y ejecutar el archivo completo. Debe terminar en `COMMIT` sin errores.
5. Abrir `002_datos_ejemplo.sql` y ejecutar el archivo completo una sola vez. Su consulta final devuelve las seis variantes y los SKU.
6. Abrir `004_usuarios.sql` y ejecutar el archivo completo una sola vez: añade usuarios vacía.
7. Ejecutar el recuento siguiente para comprobar el resultado.

Las contraseñas se introducen en el cliente de conexión: no se guardan en estos scripts ni se publican en el repositorio. Cada integrante crea su propia base; GitHub comparte el esquema, no los datos del servidor local.

```sql
SELECT 'clientes' AS tabla, COUNT(*) AS registros FROM clientes
UNION ALL SELECT 'productos', COUNT(*) FROM productos
UNION ALL SELECT 'variantes', COUNT(*) FROM variantes
UNION ALL SELECT 'pedidos', COUNT(*) FROM pedidos
UNION ALL SELECT 'detalles_pedido', COUNT(*) FROM detalles_pedido
UNION ALL SELECT 'usuarios', COUNT(*) FROM usuarios;
```

Resultado inicial: clientes 2; productos 3; variantes 6; pedidos 0; detalles_pedido 0; usuarios 0. Los identificadores pueden tener saltos tras pruebas o errores: no se exige que sean consecutivos.

## Actualizar una base existente

Si ya existen clientes, productos, variantes, pedidos y detalles_pedido, no repetir
001 ni cargar otra vez 002. En Query Tool comprobar SELECT current_database() y
SELECT to_regclass('public.usuarios'). Para phrenetic_dev sin usuarios, ejecutar
solo 004_usuarios.sql completo. Debe terminar en COMMIT y conservar todos los datos.
Si usuarios ya existe, revisar su estructura; el archivo no es repetible y no
recrea tablas. La actualización no crea cuentas ni convierte clientes en usuarios.

Después de instalar las dependencias actualizadas puede crearse un administrador
con python -m app.commands.crear_admin desde una terminal interactiva en la raíz.
El comando usa DB_NAME de .env. Consultar [la guía detallada](../docs/usuarios.md)
antes de crear la cuenta. La contraseña de esa cuenta es distinta de DB_PASSWORD.

## Alternativa con psql

Desde la carpeta `database`, con `psql` disponible en PATH:

```text
psql -X -v ON_ERROR_STOP=1 -h localhost -p 5432 -U postgres -d phrenetic_dev -f 001_esquema.sql
psql -X -v ON_ERROR_STOP=1 -h localhost -p 5432 -U postgres -d phrenetic_dev -f 002_datos_ejemplo.sql
psql -X -v ON_ERROR_STOP=1 -h localhost -p 5432 -U postgres -d phrenetic_dev -f 004_usuarios.sql
psql -X -v ON_ERROR_STOP=1 -h localhost -p 5432 -U postgres -d phrenetic_dev -f 003_pruebas_restricciones.sql
```

`-X` ignora personalizaciones de psql; `ON_ERROR_STOP` detiene el archivo ante un error no controlado; `-d` selecciona la base y `-f` el archivo. En Windows, si psql no está en PATH, puede abrirse SQL Shell o utilizarse su ruta de instalación. La creación de la base es un paso separado.

## Modelo y reglas

- Clientes: nombre y correo obligatorios, correo único y normalizado; teléfono opcional.
- Productos: nombre obligatorio; marca y descripción opcionales. Precio final en EUR con IVA incluido, positivo y común a todas las variantes. El desglose fiscal requerirá una modificación acordada antes de registrar ventas reales.
- Variantes: producto, talla de 36 a 40 sin medias tallas, color verde/amarillo/rojo, stock entero no negativo y activo. No se repite producto+talla+color.
- Pedidos: cliente existente, fecha automática y estado pendiente/completado/cancelado.
- Usuarios: correo de acceso único y normalizado, hash de contraseña, rol admin/operador/cliente y estado. Solo rol cliente requiere cliente_id único; el personal no tiene ficha comercial.
- Detalles: una línea por variante en cada pedido; cantidad positiva y precio histórico positivo. El total se calcula, no se almacena duplicado.
- Las claves foráneas usan `ON DELETE RESTRICT`; no se eliminan ventas en cascada. La API usará desactivación o cancelación para conservar el historial.

## SKU automático y límites del catálogo inicial

El trigger genera `VAR-36-VER`, por ejemplo, al insertar una variante. La aplicación omite el campo SKU en el alta. El mapa actual reconoce CristianVarela, WaveSound y MonicaOsmo, con códigos VAR/WAVE/MON, y VER/AMA/ROJ para colores.

El trigger impide transformar una variante existente cambiando producto, talla, color o SKU. Stock y activo sí pueden cambiar. Para otra combinación se crea otra variante y se desactiva la anterior.

Añadir modelos nuevos requiere acordar su código y ampliar la función mediante una migración. Cambiar el nombre de un modelo puede impedir crear nuevas variantes mientras no se actualice el mapa; los SKU anteriores no se regeneran. El esquema no impone nombres de producto únicos, pero un conflicto de SKU se rechaza.

## Validación

El archivo 003 comprueba stock negativo, talla 41, color azul, correo duplicado,
variante duplicada, cliente inexistente, precio cero y teléfono opcional.
Revierte sus filas. Las secuencias de identidad pueden avanzar.
Las comprobaciones se ejecutan sobre una base temporal aislada.

## Reglas de pedidos y estado de implementación

El esquema no garantiza por sí solo pedidos con al menos una línea, precios copiados desde el catálogo, líneas inmutables ni transiciones válidas de estado. La API debe comprobar cliente y catálogo activos y guardar pedido, detalles y descuento de existencias en una sola transacción, sin sobreventa concurrente.

Completar no descuenta otra vez. Cancelar solo pedidos pendientes y reponer stock una sola vez requiere una transacción y control de concurrencia. Los reintentos de creación también necesitan una decisión de idempotencia. Reposiciones y ajustes guardan stock actual, sin historial de movimientos.

La API ya implementa y verifica conexión PostgreSQL, clientes, catálogo, variantes, stock y creación transaccional de pedidos. Completar y cancelar pedidos también están implementados con control de concurrencia. Consultar docs/pedidos.md para el contrato de creación y reintentos.

## Conectar la aplicación a PostgreSQL

Desde la raíz de Zapateria_Phrenetic, completar el archivo local .env con DB_HOST,
DB_PORT, DB_NAME, DB_USER y DB_PASSWORD. La base de desarrollo es phrenetic_dev.
DB_PASSWORD debe contener la contraseña local del usuario seleccionado.
La plantilla .env.example se comparte con valores ficticios.

app/db/session.py utiliza Settings para leer esos valores. URL.create construye
la dirección PostgreSQL con Psycopg y admite caracteres especiales en la contraseña.
get_engine crea y conserva el motor cuando se solicita por primera vez.
pool_pre_ping comprueba las conexiones reutilizadas y connect_timeout limita
la espera de conexión. hide_parameters oculta parámetros en los mensajes SQL.

get_session_factory conserva la fábrica, que crea una sesión nueva para cada uso.
app/api/dependencies.py proporciona get_db a las rutas mediante Depends.
Al terminar una petición cierra su sesión y, si falla, ejecuta rollback.
Cada operación de escritura decide cuándo confirmar su transacción completa.
Un pedido con varias líneas y cambios de stock se confirmará en un único commit.

Desde Git Bash en la raíz, con el entorno activado, comprobar la conexión:

~~~bash
python - <<'PY'
from sqlalchemy import text
from app.db.session import get_engine

with get_engine().connect() as connection:
    print(connection.execute(text("SELECT 1")).scalar_one())
    print(connection.execute(text("SELECT current_database()")).scalar_one())
PY
~~~

El resultado esperado es 1 y phrenetic_dev. Las tablas y los datos se preparan
con los scripts SQL de esta guía antes de la conexión de la aplicación.

Para probar la aplicación y la gestión de sesiones:

~~~bash
python -m pytest app/tests -q
~~~

Las pruebas de test_connection.py utilizan dobles de conexión y sesión para
comprobar configuración, cierre y rollback, sin escribir en la base de desarrollo.
La infraestructura exclusiva de tests se prepara con python -m app.db.prepare_tests; consultar docs/pruebas.md.

## Modelos SQLAlchemy

app/db/base.py define Base, que reúne los metadatos de las seis tablas.
Los modelos se importan desde app.modelos. Cada archivo representa una tabla:

| Clase | Tabla |
|---|---|
| Cliente | clientes |
| Producto | productos |
| Variante | variantes |
| Pedido | pedidos |
| DetallePedido | detalles_pedido |

Mapped describe el tipo de un atributo y mapped_column representa su columna.
relationship permite recorrer las relaciones, por ejemplo variante.producto,
producto.variantes, cliente.pedidos y pedido.detalles. Esas colecciones se consultan
mientras la sesión está abierta.

Los identificadores usan Identity(always=True). Los precios usan Numeric(10, 2)
y valores Decimal. Teléfono, marca y descripción admiten NULL.
Variante.sku utiliza FetchedValue para recuperar el valor que genera el trigger
SQL. La función y el trigger se instalan mediante 001_esquema.sql.

Las relaciones de padre a hijos usan passive_deletes="all" para que PostgreSQL
aplique sus claves foráneas RESTRICT al intentar borrar registros referenciados.
La API aplicará desactivación para clientes y catálogo y cancelación para pedidos.

Desde Git Bash, en la raíz y con el entorno activado, consultar una variante:

~~~bash
python - <<'PY'
from sqlalchemy import select
from app.db.session import get_session_factory
from app.modelos import Variante

with get_session_factory()() as session:
    variante = session.scalar(
        select(Variante).where(Variante.sku == "VAR-36-VER")
    )
    print(variante.sku, variante.producto.nombre, variante.producto.precio)
PY
~~~

Con el catálogo inicial se obtiene VAR-36-VER, CristianVarela y 49.90.
El esquema se prepara mediante SQL. La aplicación utiliza los metadatos para
consultar y persistir sobre las tablas existentes.

La verificación de esta entrega contrastó columnas, tipos, nulabilidad e identidad
con phrenetic_dev mediante lectura. En PostgreSQL temporal se comprobó también
inserción de variante con SKU generado, valores por defecto, pedido con detalle,
precio histórico y rechazo de borrado de un producto referenciado.


## Actualizar el nombre del modelo

El nombre actual es CristianVarela. En una base existente, ejecutar
005_cristianvarela.sql en Query Tool sobre la base correcta. El script actualiza
el nombre anterior y reemplaza la función de SKU sin recrear tablas, variantes
ni pedidos. Conserva VAR como prefijo y puede repetirse. Usa una transacción
y límites de espera: si falla, comprobar el error y ejecutar ROLLBACK si queda
una transacción abierta antes de repetir. No repetir 001 ni 002.

En una instalación nueva, 001 y 002 ya usan CristianVarela; 005 también puede
ejecutarse después de 004 para mantener la misma secuencia de preparación.
La preparación automática de phrenetic_test aplica 005 tras validar el esquema.
Una modificación por SQL directo no invalida Redis: esperar el TTL del catálogo
(30 segundos por defecto) antes de verificarlo en la API, o invalidar la caché
mediante el mecanismo de la aplicación. pgAdmin muestra el nombre actualizado
al volver a ejecutar la consulta de productos.

## Avisos de correo

`006_notificaciones.sql` añade la tabla técnica `notificaciones` y su índice,
sin modificar datos comerciales. Ejecutar una sola vez en desarrollo antes de
activar avisos. La preparación de tests la incorpora en `phrenetic_test`.
La API no crea tablas al arrancar. Véase [la guía](../docs/integracion-externa.md).


### Reintentos y recuperación

`007_reintentos_notificaciones.sql` amplía `notificaciones` con calendario,
reserva temporal, ventana e inmutabilidad del mensaje. Ejecutar una sola vez
después de 006, con trabajadores detenidos. No modifica datos comerciales.
Los casos inciertos anteriores pasan a revisión sin reenvío. La preparación de
tests añade esta actualización cuando falta. No usar trabajadores antiguos tras
la ampliación. Detalle y comandos en [la guía](../docs/integracion-externa.md).

## Cuentas temporales y desafíos de acceso (008)

En una base ya preparada hasta 007, ejecutar una vez el archivo completo
`008_cuentas_temporales_mfa.sql`, comprobando antes `SELECT current_database()`.
No repetir 001 ni 002. Añade `usuarios.fecha_expiracion` nullable y la tabla
`desafios_mfa`. Las cuentas existentes conservan sus datos y quedan permanentes
con NULL; no se cambian contraseñas, roles ni relaciones comerciales.
Las nuevas cuentas del registro público caducan a las tres horas por lógica de
aplicación. El arranque de la API no aplica esta actualización automáticamente.
En una instalación nueva, completar también 005, 006, 007 y 008 por orden.
La preparación de tests incorpora 008 exclusivamente en la base de pruebas.
Consultar [autenticación](../docs/autenticacion.md) para SMTP y verificaciones.
