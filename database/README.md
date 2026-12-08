# Base de datos de Phrenetic Shoes

## Elegir el recorrido

- **Base vacía:** seguir «Instalación completa con pgAdmin».
- **Base con datos:** seguir «Actualizar una base existente»; no inicializarla otra vez.
- **Docker:** usar el [servicio schema](../docs/docker.md), exclusivo de phrenetic_container.
- **Pruebas:** usar `python -m app.db.prepare_tests`, exclusivo de phrenetic_test.
- **Respaldo o recuperación:** seguir [Mantenimiento](../docs/mantenimiento.md).

El esquema completo tiene ocho tablas. FastAPI y SQLAlchemy utilizan las tablas
existentes: el arranque no aplica SQL ni crea cuentas o datos de ejemplo.
Los scripts versionados son la fuente del esquema; el
[diagrama](../docs/modelo-datos/README.md) representa sus ocho tablas y relaciones.

## Archivos y orden

| Archivo | Función | Ejecución |
|---|---|---|
| 001_esquema.sql | Cinco tablas comerciales, restricciones, índices y SKU | Una vez, sobre base vacía |
| 002_datos_ejemplo.sql | Dos clientes, tres modelos y seis variantes ficticias | Opcional; una vez tras 001, antes de usar la base |
| 003_pruebas_restricciones.sql | Pruebas que revierten sus filas | No es una migración; usar solo una base de pruebas con los ejemplos |
| 004_usuarios.sql | Usuarios y relación única opcional con clientes | Una vez tras 001 |
| 005_cristianvarela.sql | Nombre del modelo y función SKU, conservando VAR | Tras 004; este archivo sí es repetible |
| 006_notificaciones.sql | Avisos persistidos por pedido | Una vez tras 005 |
| 007_reintentos_notificaciones.sql | Calendario, reservas y mensaje inmutable | Una vez tras 006, con trabajadores detenidos |
| 008_cuentas_temporales_mfa.sql | Caducidad de cuentas y desafíos MFA | Una vez tras 007 |

No tratar todos los scripts como repetibles. 007 también actualiza estados
anteriores inciertos a revisión: leer el archivo antes de aplicarlo sobre datos.

## Instalación completa con pgAdmin

Requisitos locales comprobados: PostgreSQL 18.6 en ejecución y dependencias del
[README](../README.md#instalación-local-en-windows). Esta instalación usa
phrenetic_dev; Docker y cloud tienen bases y credenciales diferentes.

1. Conectar al servidor local en pgAdmin. En Databases → Create → Database,
   crear `phrenetic_dev`. Si ya existe, revisar sus tablas antes de continuar.
2. Abrir Tools → Query Tool desde esa base y ejecutar:

   ```sql
   SELECT current_database(), current_user, version();
   SELECT table_name FROM information_schema.tables
   WHERE table_schema='public' AND table_type='BASE TABLE' ORDER BY table_name;
   ```

   Debe aparecer phrenetic_dev y ninguna tabla de la aplicación. Si hay tablas,
   detener este recorrido y pasar a actualización; no borrarlas.
3. Abrir y ejecutar **todo** `001_esquema.sql`. Comprobar COMMIT sin errores.
4. Si se quieren ejemplos, ejecutar todo `002_datos_ejemplo.sql` una sola vez.
   Sin ejemplos, las tablas comerciales empiezan vacías. No crea cuentas.
5. Ejecutar por separado 004, 005, 006, 007 y 008, en ese orden. Comprobar cada
   resultado antes de abrir el siguiente. 003 no forma parte de este recorrido.
6. Si un archivo falla, no continuar. Si Query Tool mantiene una transacción
   abortada, ejecutar ROLLBACK; revisar el error y el esquema antes de repetir.
   Cada archivo contiene su propia transacción: no envolver varios sin revisarlos.
7. Verificar las ocho tablas con la consulta siguiente. Con ejemplos recién
   cargados: clientes=2, productos=3, variantes=6; las otras cinco tablas=0.
8. Completar `.env`, generar JWT y configurar MFA siguiendo el README. Crear el
   primer administrador mediante [el comando interactivo](../docs/usuarios.md#crear-una-cuenta-administradora).
9. Arrancar la API desde el README y comprobar acceso, catálogo y Swagger.
   `/health` por sí solo no certifica que el esquema esté completo.

```sql
SELECT 'clientes' AS tabla, COUNT(*) AS registros FROM clientes
UNION ALL SELECT 'productos', COUNT(*) FROM productos
UNION ALL SELECT 'variantes', COUNT(*) FROM variantes
UNION ALL SELECT 'pedidos', COUNT(*) FROM pedidos
UNION ALL SELECT 'detalles_pedido', COUNT(*) FROM detalles_pedido
UNION ALL SELECT 'usuarios', COUNT(*) FROM usuarios
UNION ALL SELECT 'notificaciones', COUNT(*) FROM notificaciones
UNION ALL SELECT 'desafios_mfa', COUNT(*) FROM desafios_mfa;
```

Los identificadores pueden tener saltos después de errores o pruebas. No se
renumeran. Los recuentos anteriores solo describen la carga inicial, no una base
con usuarios, pedidos o notificaciones posteriores.

## Alternativa con psql en PowerShell

Desde la raíz del repositorio, ajustar la ruta si PostgreSQL está instalado en
otra carpeta. Estos comandos son para **una base nueva**, no para actualizar.
La contraseña se introduce cuando psql la solicita; no se añade a la línea.

```powershell
$psql = 'C:\Program Files\PostgreSQL\18\bin\psql.exe'
# Crear phrenetic_dev previamente en pgAdmin y comprobar que está vacía.
$archivos = @(
  '001_esquema.sql',
  # Añadir aquí '002_datos_ejemplo.sql' solo si se quieren ejemplos.
  '004_usuarios.sql', '005_cristianvarela.sql',
  '006_notificaciones.sql', '007_reintentos_notificaciones.sql',
  '008_cuentas_temporales_mfa.sql'
)
foreach ($archivo in $archivos) {
  & $psql -X -W -v ON_ERROR_STOP=1 -h localhost -p 5432 -U postgres -d phrenetic_dev -f "database/$archivo"
  if ($LASTEXITCODE -ne 0) { throw "Archivo interrumpido: $archivo. Revisar antes de continuar." }
}
```

`-X` ignora personalizaciones; `-W` pide contraseña; ON_ERROR_STOP impide continuar
el archivo después de un error. No se usa --single-transaction: cada SQL ya tiene
BEGIN/COMMIT. El bucle detiene la secuencia, pero no revierte archivos que ya
terminaron correctamente. Si se interrumpe, diagnosticar antes de reanudar.

## Actualizar una base existente

1. Identificar base, versión del código y responsable. No confundir phrenetic_dev,
   phrenetic_test, phrenetic_container ni phrenetic_cloud.
2. Hacer un respaldo y probar su recuperación según [Mantenimiento](../docs/mantenimiento.md).
3. Detener la API y los trabajadores que escriben mientras se actualiza. Desactivar
   la programación no cancela un trabajador que ya esté ejecutándose.
4. Revisar tablas, columnas, restricciones, índices, funciones y triggers.
   No hay una tabla de historial de migraciones: los nombres de archivos por sí
   solos no prueban qué está aplicado. La consulta siguiente solo orienta.

   ```sql
   SELECT current_database(), current_user, version();
   SELECT table_name FROM information_schema.tables
   WHERE table_schema='public' AND table_type='BASE TABLE' ORDER BY table_name;
   SELECT table_name, column_name, data_type, is_nullable
   FROM information_schema.columns WHERE table_schema='public'
     AND table_name IN ('usuarios','notificaciones','desafios_mfa')
   ORDER BY table_name, ordinal_position;
   SELECT tablename,indexname FROM pg_indexes WHERE schemaname='public'
   ORDER BY tablename,indexname;
   ```

5. Elegir solo ampliaciones faltantes, en orden, utilizando esta orientación:

   | Estado observado | Decisión |
   |---|---|
   | Faltan todas las tablas comerciales | Solo si la base está realmente vacía, recorrido de instalación |
   | Solo existe parte de las cinco tablas comerciales | Detener; revisar una preparación parcial, no aplicar 001 a ciegas |
   | Existen las cinco comerciales y falta usuarios | Revisar/aplicar 004 |
   | Mapa SKU o nombre necesita la actualización | Revisar/aplicar 005, que es repetible |
   | Falta notificaciones | Revisar/aplicar 006 |
   | Existe notificaciones y faltan todas las columnas añadidas por 007 | Revisar/aplicar 007 con trabajadores detenidos |
   | Falta usuarios.fecha_expiracion y falta desafios_mfa | Revisar/aplicar 008 |
   | Solo está parte de una ampliación, o una definición no coincide | Detener y resolver la diferencia; no borrar ni marcar como aplicada |

6. Ejecutar cada ampliación completa; si falla, detener y revisar. No repetir 001,
   002, 004, 006, 007 ni 008 sobre una estructura que ya los contenga.
7. Revisar los permisos del rol de aplicación, incluido el
   [borrado administrativo](../docs/clientes.md#permisos-del-rol-postgresql-de-la-api).
   No usar un superusuario como cuenta habitual de la API.
8. Actualizar dependencias y reiniciar la versión compatible de API y trabajador.
   Comprobar login/MFA, catálogo, pedido y cancelación con datos ficticios
   autorizados, revisando stock, datos previos y errores. Registrar qué se aplicó.

No hay scripts de migración inversa automáticos. Un fallo de archivo no revierte
las ampliaciones anteriores ya confirmadas. La recuperación de datos se prepara
antes, no improvisando DROP ni volviendo a cargar los ejemplos.

## Modelo y reglas

- Clientes: nombre y correo obligatorios, correo único y normalizado; teléfono opcional.
- Productos: nombre obligatorio; marca y descripción opcionales. Precio final en EUR con IVA incluido, positivo y común a todas las variantes. El desglose fiscal requerirá una modificación acordada antes de registrar ventas reales.
- Variantes: producto, talla de 36 a 40 sin medias tallas, color verde/amarillo/rojo, stock entero no negativo y activo. No se repite producto+talla+color.
- Pedidos: cliente existente, fecha automática y estado pendiente/completado/cancelado.
- Usuarios: correo de acceso único y normalizado, hash de contraseña, rol admin/operador/cliente y estado. Solo rol cliente requiere cliente_id único; el personal no tiene ficha comercial.
- Detalles: una línea por variante en cada pedido; cantidad positiva y precio histórico positivo. El total se calcula, no se almacena duplicado.
- Las claves foráneas usan `ON DELETE RESTRICT`; no se eliminan ventas en cascada. La API usa desactivación y cancelación para conservar historial. El borrado definitivo
  administrativo elimina explícitamente dependencias en una transacción; no usa CASCADE.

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

app/db/base.py define Base, que reúne los metadatos de las ocho tablas.
Los modelos se importan desde app.modelos. Cada archivo representa una tabla:

| Clase | Tabla |
|---|---|
| Cliente | clientes |
| Producto | productos |
| Variante | variantes |
| Pedido | pedidos |
| DetallePedido | detalles_pedido |
| Usuario | usuarios |
| Notificacion | notificaciones |
| DesafioMFA | desafios_mfa |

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
La API aplica desactivación para clientes y catálogo y cancelación para pedidos.
El borrado definitivo administrativo elimina sus dependencias explícitamente,
con las comprobaciones y la transacción descritas en la guía de clientes.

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
