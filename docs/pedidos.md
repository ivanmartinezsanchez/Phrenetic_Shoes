# Crear pedidos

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
respuesta, comprobar los pedidos en la base antes de repetir; la consulta de
pedidos por API se desarrolla en la siguiente tarea.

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

Esta prueba crea un pedido persistente. Utilizar datos de prueba. Completar y
cancelar pedidos se implementan en sus próximas tarjetas; no simular una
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
