# Crear variantes con SKU automático

Una variante representa una combinación de modelo, talla y color. Su precio se
consulta en el modelo. POST /variantes crea una variante activa y devuelve HTTP 201.

| Campo de entrada | Regla |
|---|---|
| producto_id | ID entero positivo del modelo existente y activo. |
| talla | Texto: "36", "37", "38", "39" o "40". |
| color | "verde", "amarillo" o "rojo", en minúsculas. |
| stock | Entero entre 0 y 2147483647. Opcional: por defecto 0. |

Los números de producto_id y stock deben ser enteros JSON. No se admiten textos
numéricos, decimales ni booleanos para esos campos. Los campos adicionales,
incluidos sku, activo, id y precio, producen 422.

## Generación del SKU

El servicio inserta producto_id, talla, color y stock. Omite sku y activo.
El trigger asignar_sku_variante genera el SKU y SQLAlchemy recupera su valor;
la base establece activo=true.

| Modelo | Código |
|---|---|
| Varela | VAR |
| WaveSound | WAVE |
| MonicaOsmo | MON |

Los códigos de color son VER, AMA y ROJ. Por ejemplo, Varela talla 38 rojo
produce VAR-38-ROJ. El nombre del modelo se compara ignorando mayúsculas y espacios
exteriores simples, conforme a la función SQL existente.

Registrar otros nombres de modelo está permitido, pero crear sus variantes requiere
ampliar primero el mapa de códigos de PostgreSQL y actualizar la validación del
servicio y sus pruebas. Hasta entonces el alta de variantes devuelve 409.

La combinación producto_id+talla+color es única. El SKU también es único en toda
la tabla: dos modelos con el mismo nombre podrían producir un conflicto de SKU.
Una variante desactivada conserva su combinación y código reservados. La base
rechaza los duplicados, incluso si llegan peticiones simultáneas.

## Probar desde Swagger

1. Arrancar la API desde la raíz con el entorno activado:

   ```bash
   python -m uvicorn app.main:app --reload --port 8011
   ```

2. Abrir http://127.0.0.1:8011/docs y ejecutar GET /productos. Elegir un modelo
   activo de los tres nombres admitidos y anotar su ID.
3. Consultar GET /productos/{producto_id}. Elegir una talla y color que todavía
   no aparezcan en sus variantes. Las variantes inactivas también ocupan su combinación.
4. Abrir POST /variantes, pulsar Try it out y enviar los datos. Por ejemplo,
   si el modelo elegido tiene ID 1 y la combinación 38/rojo está libre:

   ```json
   {"producto_id": 1, "talla": "38", "color": "rojo", "stock": 5}
   ```

5. Execute debe devolver 201 con id, producto_id, sku, talla, color, stock y activo.
   En el ejemplo de Varela el SKU será VAR-38-ROJ. Los IDs dependen de tu base.
6. Consultar de nuevo el modelo para ver su nueva variante y el precio común.

Cada petición válida crea un registro persistente. Repetir la misma petición
devuelve 409 y conserva el stock anterior; no repone existencias.

## Respuestas y transacciones

- 201: variante creada.
- 404: el modelo no existe.
- 409: modelo desactivado, sin código acordado, combinación o SKU duplicado.
- 422: entrada inválida.

El servicio bloquea la fila del modelo durante la transacción, usando el mismo
criterio que su edición y baja. Así coordina la comprobación del nombre y estado
con esas operaciones. Al fallar se revierte la transacción y se cierra la sesión.
El evento Variante registrada se emite después de confirmar, sin datos de entrada.

## Archivos y pruebas

- app/schemas/variante.py: entrada validada y respuesta.
- app/services/variantes.py: comprobación del modelo y persistencia.
- app/api/variantes.py y app/api/routes.py: operación y registro del router.
- app/tests/test_variantes.py: 45 combinaciones, límites, duplicados, rollback,
  SKU generado en SQL, disponibilidad de la sesión tras error y documentación.

```bash
python -m app.db.prepare_tests
python -m pytest -q
```

Las pruebas utilizan phrenetic_test con reversión de registros. Esta tarea no
cambia el esquema, los scripts ni los datos de phrenetic_dev.


## Consultar por ID y SKU

GET /variantes/{variante_id} devuelve la variante por su ID entero positivo.
GET /variantes/sku/{sku} busca el código exacto, incluidas las mayúsculas, por
ejemplo VAR-38-ROJ. Ambas consultas incluyen variantes inactivas y variantes cuyo
modelo se ha desactivado. El resultado tiene los mismos siete campos que el alta.

Un ID o SKU inexistente devuelve 404 con el mensaje La variante no existe. Los
IDs fuera del rango positivo BIGINT y los SKU de más de 64 caracteres o con
carácter nulo producen 422. Un SKU escrito en minúsculas no coincide con el
código generado en mayúsculas y devuelve 404. Las consultas no modifican datos.
Para explorar variantes por talla, color o disponibilidad, utilizar GET /productos.

## Desactivar una variante

DELETE /variantes/{variante_id} devuelve 200 con activo=false. Realiza una baja
lógica: conserva el registro, su identidad producto/talla/color/SKU, existencias
y detalles de pedidos. El estado del modelo y el de otras variantes se conservan.
Repetir DELETE devuelve el mismo resultado. Si no existe devuelve 404; un ID
inválido produce 422. No se incluye reactivación ni edición de identidad.

La variante deja de aparecer al filtrar disponible=true, pero sigue apareciendo
en las consultas generales y por ID o SKU. Su código y combinación siguen
reservados: crear otra variante igual produce 409. Desactivarla no devuelve ni
consume stock. El precio histórico de una venta se conserva en detalles_pedido.

En Swagger:

1. Consultar un modelo y anotar ID y SKU de una variante de prueba.
2. Ejecutar GET /variantes/{variante_id} y GET /variantes/sku/{sku}. Comparar:
   ambas respuestas deben contener la misma variante.
3. Ejecutar DELETE /variantes/{variante_id}. Esta acción persiste en la base
   configurada, por lo que conviene usar una variante creada para practicar.
4. Repetir las consultas: activo será false y el stock seguirá igual.
5. Repetir DELETE: debe devolver 200 con la misma información.

La baja bloquea la fila de la variante durante su transacción y confirma antes
de emitir el evento Variante desactivada. El evento no contiene datos de entrada
y solo se emite cuando cambia el estado. Las pruebas verifican consultas, errores,
baja repetida, disponibilidad y conservación de ventas, identidad y existencias.
