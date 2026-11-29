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
| CristianVarela | VAR |
| WaveSound | WAVE |
| MonicaOsmo | MON |

Los códigos de color son VER, AMA y ROJ. Por ejemplo, CristianVarela talla 38 rojo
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
   En el ejemplo de CristianVarela el SKU será VAR-38-ROJ. Los IDs dependen de tu base.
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
inválido produce 422. La identidad de la variante no se edita.

### Reactivar una variante

POST `/variantes/{id}/reactivar`, para administración y operaciones. Devuelve 200
con la variante activa o 404 si no existe. Es idempotente: repetir la llamada no
duplica avisos. Conserva SKU, talla, color, stock e historial. Puede reactivarse
aunque su modelo esté inactivo; para comprarla también debe estar activo el
modelo y haber stock suficiente. No reactiva el modelo. Tras confirmar el cambio
se invalida la caché y se publica el aviso de catálogo.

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

## Reposiciones y ajustes de stock

Estas operaciones trabajan con la cantidad actual y devuelven 200 con la variante
actualizada. El cuerpo tiene un único campo obligatorio: cantidad, un entero JSON.
No admite cadenas numéricas, decimales, booleanos ni campos adicionales.

| Operación | Cuerpo de ejemplo | Resultado si había 5 unidades |
|---|---|---|
| POST /variantes/{variante_id}/reposiciones | {"cantidad": 3} | 8 unidades. |
| POST /variantes/{variante_id}/ajustes | {"cantidad": -2} | 3 unidades. |
| POST /variantes/{variante_id}/ajustes | {"cantidad": 2} | 7 unidades. |

Una reposición exige una cantidad positiva hasta 2147483647. Un ajuste admite
cantidades entre -2147483647 y 2147483647, excluyendo cero. El ajuste expresa una
variación: no sustituye las existencias por un total contado. Por ejemplo, si hay
5 unidades y se cuentan 3, corresponde un ajuste de -2.

El stock resultante debe estar entre 0 y 2147483647. Si una cantidad válida deja
el resultado fuera de ese rango, se devuelve 409 y se conserva el stock anterior.
Las entradas inválidas devuelven 422; una variante inexistente, 404.

Se pueden corregir existencias de variantes o modelos inactivos. La operación
conserva sus estados, identidad, SKU, precio del modelo y ventas anteriores. La
disponibilidad del catálogo se recalcula a partir del stock y los estados actuales.
Se mantiene solo el stock actual, sin tabla de historial de movimientos.

### Concurrencia y reintentos

El servicio utiliza SELECT FOR UPDATE sobre la variante antes de leer el stock.
Cada cambio espera a que termine el anterior y calcula sobre el valor confirmado.
Por ejemplo, desde 5 unidades, dos reposiciones simultáneas de 3 y 4 terminan en 12.
Dos ajustes simultáneos de -4 producen un éxito, un conflicto y un stock final de 1.
La transacción confirma la operación completa o revierte ante error.

Cada petición válida aplica de nuevo su cantidad: estas operaciones no son
idempotentes. Pulsar Execute dos veces para una reposición de 3 suma 6 en total.
Si se pierde la respuesta, comprobar el resultado antes de repetir manualmente;
esta versión no dispone de claves de idempotencia.

### Probar en Swagger

1. Consultar una variante de prueba mediante GET /variantes/{variante_id} y anotar
   sus existencias. Estas operaciones modifican la base configurada de forma persistente.
2. Abrir POST /variantes/{variante_id}/reposiciones, indicar su ID y enviar
   {"cantidad": 3}. Comprobar que el stock aumenta en tres.
3. Abrir POST /variantes/{variante_id}/ajustes y enviar {"cantidad": -2}.
   Comprobar que resta dos respecto al resultado del paso anterior.
4. Consultar de nuevo por ID o SKU para verificar el valor guardado.
5. Probar un ajuste que reste más unidades de las existentes: debe devolver 409
   y mantener el valor previo. Enviar cantidad=0 devuelve 422.

### Archivos y comprobaciones

- app/schemas/variante.py: ReposicionCreate y AjusteStockCreate validan las cantidades.
- app/api/variantes.py: publica ambas rutas en Swagger.
- app/services/variantes.py: bloquea la fila, calcula, comprueba límites y confirma.
- app/tests/test_variantes.py: validaciones, límites, errores, bajas y ventas conservadas.
- app/tests/test_stock_concurrency.py: peticiones HTTP con sesiones independientes.

La prueba concurrente necesita datos confirmados para que ambas conexiones puedan
verlos. Por eso crea registros temporales en phrenetic_test, verifica el destino
antes de escribir y elimina únicamente sus propios IDs al finalizar. El resto de
pruebas mantiene el aislamiento mediante rollback. No se limpia phrenetic_dev.

## Desde la interfaz web

Abrir http://127.0.0.1:8011/app/ e iniciar sesión. Seleccionar Catálogo.
Las cuentas cliente solo consultan disponibilidad; administradores y operadores
pueden gestionar modelos y variantes. Consultar [el recorrido de Catálogo](interfaz.md#bloque-catálogo-de-39)
para campos, filtros, reglas de SKU, confirmación de bajas y tratamiento de errores.
Las reposiciones y ajustes están disponibles en Existencias para admin y operador.
Buscar por SKU o ID, introducir una diferencia y revisar antes de confirmar.
Ver [el recorrido de Existencias](interfaz.md#bloque-existencias-de-39).
