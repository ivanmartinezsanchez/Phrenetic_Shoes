# Crear pedidos

## Autenticación y permisos

Antes de usar estas rutas en Swagger, iniciar sesión y configurar Authorize.
Admin y operador pueden gestionar pedidos de cualquier cliente activo. Una
cuenta cliente solo crea pedidos con el cliente_id de GET /auth/me y consulta
o exporta sus propios pedidos. No puede completar ni cancelar pedidos.
Intentar enviar o filtrar otro cliente_id devuelve 403; consultar un pedido
ajeno por ID devuelve 404. Sin sesión válida se devuelve 401.
Los ejemplos de completar y cancelar de esta guía requieren una cuenta de
personal. Ver [la matriz de permisos](permisos.md).


POST /pedidos crea un pedido pendiente, sus líneas y el descuento de existencias
en una sola transacción. La respuesta es HTTP 201.

## Entrada

```json
{
  "cliente_id": 1,
  "lineas": [
    {"variante_id": 1, "cantidad": 2},
    {"variante_id": 2, "cantidad": 1}
  ]
}
```

Los IDs del ejemplo deben sustituirse por los existentes en tu base. cliente_id
y variante_id son enteros positivos hasta 9223372036854775807. cantidad es un
entero entre 1 y 2147483647. Se admiten entre 1 y 1000 líneas de entrada.
No se aceptan cadenas numéricas, booleanos o decimales para los enteros.
Los campos adicionales, incluidos precio, subtotal, total y estado, se rechazan.

El cliente, cada variante y su modelo deben existir y estar activos. El stock
debe cubrir todas las cantidades agrupadas. Repetir una variante en varias líneas
suma sus cantidades y guarda un único detalle; la suma tampoco puede exceder
2147483647. Los detalles se devuelven ordenados por ID de variante.

## Precios y respuesta

El precio procede de productos.precio y se copia a detalles_pedido.precio_unitario.
Un cambio posterior en el catálogo conserva ese precio histórico. La respuesta
contiene id, cliente_id, fecha_creacion, estado, detalles y total.
Cada detalle incluye id, pedido_id, variante_id, cantidad, precio_unitario y subtotal.

El subtotal es cantidad por precio_unitario y el total suma los subtotales.
Los importes se calculan con Decimal y se devuelven como texto con dos decimales,
por ejemplo "169.70", en EUR con IVA incluido. Son campos calculados de respuesta;
no se añaden columnas subtotal o total al esquema.

## Transacción y concurrencia

La operación agrupa y valida cantidades, bloquea el cliente, los modelos por ID
ascendente y después las variantes por ID ascendente. Comprueba sus estados y
existencias vigentes antes de modificar nada. El orden común de bloqueos evita
que pedidos con las mismas variantes en distinto orden inviertan los bloqueos.
Los bloqueos de modelos coordinan precios, renombrados, altas y bajas; los de
variantes coordinan compras, reposiciones, ajustes y bajas de variantes.

Pedido, detalles y stock se confirman juntos mediante un único commit. Un error
revierte todo. Si falta stock en la segunda línea, no se descuenta tampoco la
primera. La fecha y el estado pendiente los asigna PostgreSQL.

Respuestas:

- 201: pedido completo guardado y stock descontado.
- 404: cliente o alguna variante inexistentes.
- 409: cliente o catálogo inactivo, stock insuficiente o cantidad agrupada excesiva.
- 422: estructura, campos o cantidades inválidos.
- 500: fallo interno; la sesión revierte la transacción.

## Reintentos

Esta operación no es idempotente: repetir una petición válida crea otro pedido y
descuenta stock de nuevo. No realizar reintentos automáticos. Si se pierde la
respuesta, consultar GET /pedidos antes de repetir y revisar los pedidos recientes. También se pueden comprobar en pgAdmin con las consultas siguientes.

Para comprobar en pgAdmin sin alterar datos:

```sql
SELECT id, cliente_id, fecha_creacion, estado
FROM pedidos
WHERE cliente_id = 1
ORDER BY id DESC;

SELECT pedido_id, variante_id, cantidad, precio_unitario,
       cantidad * precio_unitario AS subtotal
FROM detalles_pedido
WHERE pedido_id = 1;
```

Sustituir ambos IDs por los correspondientes. Antes de implementar reintentos
automáticos habrá que añadir un contrato de claves de idempotencia persistidas.

## Prueba manual en Swagger

1. Consultar GET /clientes y elegir un cliente activo.
2. Consultar GET /productos con disponible=true. Anotar ID de variante, stock y
   precio del modelo para cada línea.
3. Abrir POST /pedidos y enviar cantidades que no superen ese stock.
4. Pulsar Execute una sola vez. Comprobar 201, estado pendiente y los importes.
5. Consultar las variantes: el stock habrá disminuido en las unidades pedidas.

Esta prueba crea un pedido persistente. Utilizar datos de prueba. Completar y cancelar se explican más abajo; no simular una
cancelación mediante un ajuste manual, porque dejaría el pedido pendiente.

## Archivos y comprobación

- app/schemas/pedido.py: entradas, respuestas e importes calculados.
- app/services/pedidos.py: agrupación, bloqueos, validaciones y transacción.
- app/api/pedidos.py y app/api/routes.py: ruta y Swagger.
- app/tests/test_pedidos.py: importes, históricos, validaciones y rechazo total,
  incluido un fallo provocado después de insertar y antes de confirmar.
- app/tests/test_order_concurrency.py: compras simultáneas, líneas en orden inverso
  y compra concurrente con ajuste de stock.

```bash
python -m app.db.prepare_tests
python -m pytest -q
```

Las pruebas usan phrenetic_test. Las pruebas concurrentes confirman registros
temporales para compartirlos entre conexiones y eliminan solo sus propios IDs.
No se crean pedidos en phrenetic_dev durante las pruebas automatizadas.

## Consultar pedidos

GET /pedidos devuelve items, total, limit y offset. limit vale 20 por defecto y
admite de 1 a 100; offset vale 0 y admite enteros entre 0 y 9223372036854775807.
total cuenta pedidos antes de paginar. Sin pedidos se devuelve 200 con items=[]
y total=0. Si la página excede los resultados, items=[] conserva el total existente.
Los filtros por cliente, estado y fechas se explican al final de esta guía.

Los pedidos aparecen del más reciente al más antiguo, por fecha_creacion e ID
descendentes. El ID resuelve empates de fecha. Los detalles se ordenan por ID de
variante ascendente. Se incluyen todos los estados: pendiente, completado y cancelado.

GET /pedidos/{pedido_id} consulta un pedido concreto. Un ID válido inexistente
devuelve 404 con El pedido no existe. Un ID no entero, no positivo o fuera del
rango BIGINT devuelve 422. Los parámetros de paginación inválidos también dan 422.

Ambas consultas devuelven los campos de creación y además:

- cliente: datos y estado actuales del cliente.
- detalles[].variante: identidad, SKU, talla, color, stock y estado actuales de la variante.

Los importes usan exclusivamente detalles[].precio_unitario, el precio histórico
guardado al crear el pedido. Cambiar el catálogo conserva subtotal y total. Los
datos de contacto del cliente y el stock o estado de la variante son actuales;
no son una fotografía histórica de esos campos. Los registros inactivos siguen
siendo consultables desde los pedidos. Las consultas no modifican stock ni estados.

Para probar en Swagger:

1. Abrir GET /pedidos y pulsar Try it out y Execute.
2. Si items está vacío, es un resultado correcto: todavía no hay pedidos en esa base.
   Para crear uno, seguir la prueba manual de alta anterior, que sí descuenta stock.
3. Si hay pedidos, copiar un id y ejecutar GET /pedidos/{pedido_id}.
4. Revisar cliente, detalles, cantidad, precio_unitario, subtotal y total.
5. Probar GET /pedidos con limit=2 y después offset=2 para consultar otra página.

El servicio carga cliente, detalles y variantes en conjuntos para evitar consultas
separadas por cada pedido. Las respuestas ampliadas se definen en PedidoConsulta,
DetallePedidoConsulta y PedidoPage. La respuesta de POST conserva su contrato de alta.
Las pruebas verifican importes históricos, inactivos, todos los estados, listado
vacío, paginación, desempate, errores, carga agrupada y ausencia de cambios en stock.

## Completar un pedido pendiente

POST /pedidos/{pedido_id}/completar cambia únicamente estado de pendiente a
completado y devuelve 200 con los mismos campos que la creación del pedido.
No requiere cuerpo. Conserva cliente_id, fecha, detalles, precios históricos,
subtotales y total. El stock se descontó al crear el pedido y no se modifica aquí.

Solo se permite completar pendientes. Un pedido completado o cancelado devuelve
409 con Solo se pueden completar pedidos pendientes. Repetir una petición que
ya tuvo éxito devuelve 409 y conserva los datos. Un pedido inexistente devuelve
404; un ID inválido, 422. No permite reabrir pedidos.

La operación bloquea la fila del pedido antes de comprobar su estado. Si dos
peticiones intentan completarlo simultáneamente, una devuelve 200 y la otra 409.
Un fallo antes de confirmar revierte el estado. Solo tras confirmar se emite el
evento Pedido completado, sin datos de entrada.

Un pedido ya aceptado se puede completar aunque el cliente o catálogo se hayan
desactivado después o las existencias actuales sean cero. Su precio histórico se
conserva aunque haya cambiado el precio del catálogo. Estas comprobaciones de
disponibilidad corresponden al alta, que ya reservó las existencias descontándolas.

Para probar en Swagger:

1. Ejecutar GET /pedidos y elegir un pedido pendiente de prueba.
2. Anotar su ID, total y stock actual de las variantes mediante GET /variantes/{variante_id}.
3. Abrir POST /pedidos/{pedido_id}/completar, pulsar Try it out, indicar el ID y Execute.
4. Comprobar 200 y estado=completado, con el mismo total y detalles.
5. Consultar de nuevo las variantes: deben conservar el stock anotado.
6. Repetir completar: debe devolver 409 y mantener el pedido completado.

La acción es persistente. Utilizar un pedido de prueba: esta versión no incluye
reapertura y la cancelación solo admite pendientes.
Si todavía no hay pedidos, seguir primero la prueba de creación de esta guía.

Los cambios están en app/api/pedidos.py y app/services/pedidos.py. Las pruebas de
app/tests/test_pedidos.py y app/tests/test_order_concurrency.py verifican estados,
repetición, rollback, datos conservados y dos peticiones HTTP simultáneas.

## Cancelar un pedido y devolver sus unidades

POST /pedidos/{pedido_id}/cancelar, sin cuerpo, admite únicamente pedidos
pendientes. Devuelve 200 con estado=cancelado y los mismos detalles e importes
históricos. Todas las cantidades vuelven al stock actual de sus variantes.

Un pedido completado o cancelado devuelve 409 con Solo se pueden cancelar pedidos
pendientes. Repetir una cancelación no devuelve las unidades otra vez. No se
borran ventas ni se modifican fecha, cliente, cantidades o precios históricos.
Un ID inexistente devuelve 404 y un ID inválido, 422.

La devolución se permite aunque cliente, modelos o variantes estén inactivos.
Sus estados se conservan. Se devuelven las cantidades originales, incluso si el
precio actual ha cambiado. Una variante repetida en el alta ya quedó agrupada
en un detalle, por lo que se devuelve su cantidad agrupada una sola vez.

El stock devuelto se suma al stock vigente, conservando reposiciones, ajustes y
compras posteriores. Si alguna devolución supera 2147483647, se rechaza toda
la cancelación con 409: el pedido sigue pendiente y ninguna línea cambia stock.

### Transacción y concurrencia

Primero se bloquea el pedido y se comprueba que siga pendiente. Después se
bloquean sus variantes por ID ascendente. Se validan todas las devoluciones antes
de modificar stock. El cambio de estado y todas las devoluciones se confirman
juntos; cualquier error revierte ambas cosas.

Dos cancelaciones simultáneas del mismo pedido producen un 200 y un 409. Si se
intenta completar y cancelar a la vez, solo una operación gana: si se completa,
el stock permanece descontado; si se cancela, las unidades vuelven una vez.
También se prueban cancelaciones de pedidos distintos con variantes compartidas
y una cancelación simultánea con una reposición.

### Probar en Swagger

1. Consultar GET /pedidos y elegir un pedido pendiente de prueba. Anotar su ID.
2. Revisar sus detalles y anotar el stock actual de cada variante mediante GET
   /variantes/{variante_id}.
3. Abrir POST /pedidos/{pedido_id}/cancelar, pulsar Try it out, introducir el ID
   y pulsar Execute una sola vez.
4. Comprobar 200, estado=cancelado y los mismos detalles, subtotales y total.
5. Consultar las variantes: cada stock debe aumentar en la cantidad de su línea.
6. Repetir cancelar: debe devolver 409 y mantener stock y pedido sin cambios.

Si no hay pedidos pendientes, crear uno de prueba siguiendo esta guía. Crear
descuenta existencias y cancelar las devuelve. Estas operaciones persisten en
la base configurada. Un pedido cancelado no se puede completar ni reabrir.

La implementación está en app/api/pedidos.py y app/services/pedidos.py. Los tests
están en app/tests/test_pedidos.py y app/tests/test_order_concurrency.py. El evento
Pedido cancelado se registra tras confirmar, sin datos de entrada y una sola vez.

## Filtrar el listado de pedidos

GET /pedidos admite cuatro filtros opcionales, combinables con limit y offset:

| Parámetro | Uso |
|---|---|
| cliente_id | ID entero positivo del cliente, hasta 9223372036854775807. |
| estado | pendiente, completado o cancelado, en minúsculas. |
| desde | Fecha y hora con zona horaria; incluye pedidos en ese instante o posteriores. |
| hasta | Fecha y hora con zona horaria; incluye pedidos en ese instante o anteriores. |

Los filtros se combinan mediante AND: el pedido debe cumplirlos todos. Si se
omite un extremo de fecha, ese lado no se limita. Si ambos extremos son iguales,
se buscan pedidos en ese instante. Un rango invertido devuelve 422.

Utilizar fechas ISO 8601 con zona, como 2026-11-28T00:00:00+01:00 o
2026-11-27T23:00:00Z. Son el mismo instante. Las comparaciones respetan las zonas
horarias; no se asume la del ordenador. Una fecha sin hora y zona o una hora sin
zona se rechaza con 422. Para incluir un día completo, indicar ambos extremos,
por ejemplo desde=2026-11-28T00:00:00+01:00 y
hasta=2026-11-28T23:59:59.999999+01:00.

Un cliente inexistente no produce 404 en el listado: no hay coincidencias y se
devuelve 200 con items=[] y total=0. Se pueden consultar pedidos de clientes
inactivos. Un estado desconocido, ID inválido, fecha imposible o rango invertido
produce 422 con el formato habitual de errores de validación.

total cuenta solo los pedidos coincidentes antes de paginar. Se mantiene el orden
por fecha e ID descendentes. Si se omiten todos los filtros, se conserva el listado
general. Los filtros no cambian importes, pedidos ni existencias.

Para probar en Swagger:

1. Abrir GET /pedidos y pulsar Try it out.
2. Indicar estado=cancelado y ejecutar: solo aparecerán pedidos cancelados.
3. Añadir cliente_id para limitar a ese cliente.
4. Añadir desde y hasta, con zona horaria, para limitar por fecha de creación.
5. Usar limit=1 y offset=0; después offset=1 para recorrer páginas. El total
   sigue contando todas las coincidencias, incluso cuando una página está vacía.

Swagger codifica los parámetros. Al construir una URL manualmente, codificar el
signo + de una zona como %2B o utilizar Z para UTC; un + sin codificar puede
interpretarse como un espacio.

Los parámetros y el rango se validan en app/api/pedidos.py. El servicio de
app/services/pedidos.py aplica los mismos filtros al recuento y a la consulta
paginada. app/tests/test_pedidos.py verifica combinaciones, extremos inclusivos,
zonas equivalentes, rangos inválidos, páginas, ausencia de coincidencias e inactivos.

## Descargar pedidos en CSV

GET /pedidos/exportar.csv descarga pedidos.csv. Cada fila representa un pedido,
con estas columnas en este orden:

```text
id,fecha_creacion,cliente_id,cliente_nombre,estado,total
```

El total se calcula sumando cantidad por precio_unitario histórico de los detalles.
Cambiar el precio actual del catálogo no cambia lo exportado. cliente_nombre es
el nombre actual, y fecha_creacion se expresa en ISO 8601 con zona horaria.

Admite cliente_id, estado, desde y hasta con las mismas reglas del listado. Ambos
extremos de fecha son inclusivos. Exporta todas las coincidencias, sin paginación;
limit y offset no forman parte del contrato de descarga. El orden sigue siendo
fecha e ID descendentes. Si no hay coincidencias devuelve 200 con solo la cabecera.

### Formato y seguridad de los valores

- Tipo HTTP: text/csv; charset=utf-8.
- Content-Disposition: attachment; filename="pedidos.csv".
- Codificación: UTF-8 con BOM, para facilitar el reconocimiento de tildes en Excel.
- Separador: coma; decimales con punto y dos cifras, por ejemplo 99.80.
- Fin de línea: CRLF. csv.writer escapa comillas, comas y saltos de línea.
- Cache-Control: no-store, para evitar almacenar la descarga en caché HTTP.

Un nombre que empiece por =, +, - o @, también tras espacios, recibe un apóstrofo
inicial en el CSV. Lo mismo ocurre si empieza por tabulación, retorno de carro o
salto de línea. Así se evita interpretarlo como fórmula en una hoja de cálculo.
El nombre de la base de datos se conserva: la protección solo afecta a la copia
exportada. Pueden verse apóstrofos al abrir el archivo con un editor de texto.

### Descargar desde Swagger

1. Recargar http://127.0.0.1:8011/docs.
2. Abrir GET /pedidos/exportar.csv y pulsar Try it out.
3. Para exportar todo, dejar los filtros sin rellenar. Para probar el pedido
   cancelado de esta guía, indicar cliente_id=1 y estado=cancelado.
4. Pulsar Execute. Debe devolver 200 y ofrecer la descarga del archivo.
5. Guardar pedidos.csv y abrirlo en Excel o LibreOffice. Si Excel lo muestra en
   una sola columna, usar Datos > Desde texto/CSV y elegir UTF-8 y separador coma.
6. Comparar IDs y totales con GET /pedidos usando los mismos filtros.

La descarga no crea ni cancela pedidos, no cambia estados y no modifica stock.
Los filtros inválidos devuelven 422 en JSON con el formato habitual de errores.

La ruta estática /exportar.csv se declara antes de /{pedido_id}. La selección y
generación están en app/services/pedidos.py, que reutiliza los filtros del listado
y calcula los totales en una consulta agregada. El archivo se construye en memoria
antes de responder. No se incluyen líneas individuales ni datos de contacto como
correo y teléfono. Para conjuntos masivos se podrá añadir exportación por lotes.

Las pruebas en app/tests/test_pedidos.py comprueban descarga vacía, cabecera y BOM,
caracteres especiales, fórmulas, importes históricos, filtros, exportación de más
pedidos que una página, datos conservados y una única consulta de datos.

## Desde la interfaz web

Abrir http://127.0.0.1:8011/app/ e iniciar sesión. Elegir Pedidos para listar,
filtrar, consultar detalle o descargar CSV. Nuevo pedido permite preparar varias
variantes por SKU y cantidades, con subtotales y total estimados. El personal
comprueba un ID de cliente; las cuentas cliente usan su ficha autenticada.
Solo admin y operador pueden completar o cancelar pedidos pendientes, con
confirmación previa. Las operaciones usan las reglas de la API descritas arriba.
Consultar [el recorrido de Pedidos](interfaz.md#bloque-pedidos-de-39) para pasos,
permisos, importes históricos y resultados inciertos de escritura.
