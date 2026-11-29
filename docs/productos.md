# Modelos de calzado y consulta del catálogo

## Datos del modelo

POST /productos registra un modelo activo.

| Campo | Regla |
|---|---|
| nombre | Obligatorio, entre 1 y 150 caracteres después de quitar espacios exteriores. |
| precio | Obligatorio, positivo y finito, con precisión de céntimos y hasta 99999999.99. |
| marca | Opcional, null o texto de hasta 80 caracteres después de quitar espacios exteriores. |
| descripcion | Opcional, null o texto. Conserva su formato y espacios. |

El precio es final en EUR con IVA incluido y común a todas las variantes del
modelo. Se trabaja con Decimal. La respuesta lo representa como cadena con dos
decimales, por ejemplo "49.90". En la entrada se recomienda enviar esa misma
representación decimal como texto.

Los ceros finales se normalizan. Un precio como "49.900" equivale a "49.90".
Una fracción adicional de céntimo, como "49.901", produce 422.

El servidor asigna id y activo=true. Los campos adicionales producen 422.
Los textos con carácter nulo, incompatible con PostgreSQL, se rechazan.

## Usar Swagger

Desde la raíz con el entorno activado:

~~~bash
python -m uvicorn app.main:app --reload --port 8011
~~~

Abrir http://127.0.0.1:8011/docs. Desplegar POST /productos,
pulsar Try it out y utilizar este ejemplo.

~~~json
{
  "nombre": "CristianVarela",
  "precio": "49.90",
  "marca": "Phrenetic",
  "descripcion": "Modelo de calzado."
}
~~~

Al pulsar Execute se espera HTTP 201 con el identificador generado, los datos
guardados, precio "49.90" y activo=true. Si marca o descripción se omiten,
se devuelven como null.

Cada ejecución válida guarda un registro en la base configurada.
El esquema identifica los modelos por ID y permite nombres repetidos.
CristianVarela, WaveSound y MonicaOsmo ya existen al aplicar los ejemplos SQL.

## Alcance del SKU

El trigger actual reconoce estos nombres, ignorando mayúsculas y espacios exteriores:

| Modelo | Código |
|---|---|
| CristianVarela | VAR |
| WaveSound | WAVE |
| MonicaOsmo | MON |

Los colores verde, amarillo y rojo usan VER, AMA y ROJ.

POST /productos permite registrar otros nombres. Para crear variantes de esos
modelos habrá que acordar un código y ampliar la función SQL antes de utilizarlos.
El SKU es único en toda la tabla variantes. Repetir un nombre comercial puede
producir el mismo SKU para una combinación de talla y color; cada alta de variante
deberá respetar esa unicidad. Esta limitación también se describe en la guía SQL.

## Organización del código

- app/schemas/producto.py valida los campos y normaliza el precio.
- app/services/productos.py guarda el modelo y confirma la transacción.
- app/api/productos.py define el endpoint y su documentación.
- app/api/routes.py incluye las rutas de catálogo.
- El evento Modelo de calzado registrado se emite después de commit.

## Pruebas

~~~bash
python -m app.db.prepare_tests
python -m pytest app/tests -q
~~~

app/tests/test_productos.py cubre precio mínimo y máximo, representación decimal,
campos opcionales, longitudes, datos inválidos, nombres adicionales y documentación.
Las pruebas se ejecutan en phrenetic_test y revierten sus registros.

## Consultar el catálogo

GET /productos devuelve items, total, limit y offset. Cada elemento contiene los
datos del modelo y una lista variantes con id, producto_id, sku, talla, color,
stock y activo. El precio aparece en el modelo y es común a sus variantes.

| Parámetro | Significado |
|---|---|
| limit | Modelos por página: de 1 a 100; por defecto 20. |
| offset | Modelos que se saltan: desde 0; por defecto 0. |
| modelo | Fragmento del nombre, sin distinguir mayúsculas. Los caracteres %, _ y / son literales. |
| talla | 36, 37, 38, 39 o 40. |
| color | verde, amarillo o rojo. |
| disponible | true: variante activa con stock positivo y modelo activo; false: variantes que no cumplen esa condición. |
| activo | Estado del modelo: true o false. Si se omite incluye ambos. |

Sin filtros de variantes aparecen también los modelos sin variantes. Si se indica
talla, color o disponible, el modelo necesita una variante que cumpla todos los
filtros a la vez. La respuesta incluye únicamente las variantes coincidentes.
Un modelo puede aparecer tanto en disponible=true como en disponible=false si
tiene variantes en ambos estados. Un modelo sin variantes queda fuera de ambos.

El orden es por ID ascendente, tanto en modelos como en variantes. total cuenta
modelos coincidentes antes de paginar, aunque la página esté vacía. Una variante
adicional no consume otro puesto en la página. Los parámetros inválidos dan 422.

En Swagger, abrir GET /productos, pulsar Try it out y probar:

1. Sin filtros: consultar el catálogo completo por páginas.
2. modelo=CristianVarela, talla=36, color=verde, disponible=true: buscar esa combinación.
3. limit=2 y offset=0; después offset=2: recorrer páginas.
4. disponible=false: revisar variantes sin disponibilidad.

GET /productos/{producto_id} devuelve el modelo con todas sus variantes, incluidas
las inactivas, o 404 si no existe. Un ID inválido produce 422. Consultar estos
endpoints no modifica los datos.

## Implementación de las consultas

app/schemas/variante.py describe las variantes devueltas; los modelos de respuesta
de catálogo y página están en app/schemas/producto.py. El servicio filtra antes de
paginar y carga las variantes en conjunto para evitar una consulta por modelo.
La relación Producto.variantes fija el orden de sus resultados.

Las pruebas de catálogo cubren combinaciones de filtros, disponibilidad, modelos
sin variantes, páginas, límites, errores, orden estable y carga eficiente. También
comprueban que una consulta filtrada no contamina una consulta posterior completa.


## Actualizar y desactivar modelos

PUT /productos/{producto_id} sustituye los datos del modelo. nombre y precio son
obligatorios; omitir marca o descripcion las deja en null. Se aplican las mismas
validaciones que al registrar. El ID y activo los controla el servidor. Editar un
modelo inactivo conserva su estado. Los precios unitarios de pedidos anteriores
permanecen guardados en detalles_pedido.

El nombre se puede cambiar si el modelo no tiene variantes. Con variantes, cualquier
cambio de nombre devuelve 409 y descarta toda la actualización, incluido el precio.
Esto también afecta a cambios de mayúsculas. Se conserva el nombre normalizado
actual para proteger los SKU. No se modifica la función SQL ni se regeneran códigos.
Los nombres nuevos siguen sujetos al mapa de códigos descrito arriba antes de
registrar variantes. Una futura ampliación del mapa requiere revisar ese criterio.

DELETE /productos/{producto_id} devuelve 200 con activo=false. Conserva el modelo,
sus variantes (incluido su estado individual), stock, pedidos y detalles. Como la
disponibilidad exige un modelo activo, sus variantes dejan de estar disponibles.
Repetir DELETE devuelve el mismo resultado.

### Reactivar un modelo

POST `/productos/{id}/reactivar`, para administración y operaciones. Devuelve 200
con el modelo activo o 404 si no existe. Repetir la llamada devuelve el mismo
resultado sin duplicar avisos. No modifica variantes, precios, stock ni historial.
Invalida la caché del catálogo y publica el aviso después de confirmar el cambio.
La disponibilidad requiere modelo y variante activos y stock suficiente.
Un modelo inexistente devuelve 404 y un ID inválido, 422.

En Swagger, consultar primero GET /productos/{producto_id}, copiar su nombre y
probar PUT con ese nombre y un precio positivo. Para conservar marca y descripción,
enviarlas también. Comprobar con GET el precio actualizado. DELETE desactiva el
modelo de forma persistente: utilizar un modelo de prueba cuando se quiera ensayar.

El servicio bloquea la fila del modelo durante edición y baja lógica para coordinar
operaciones concurrentes. Los eventos de registro no contienen los datos enviados.
Estas operaciones no ejecutan cambios de estructura de la base de datos.

## Desde la interfaz web

Abrir http://127.0.0.1:8011/app/ e iniciar sesión. Seleccionar Catálogo.
Las cuentas cliente solo consultan disponibilidad; administradores y operadores
pueden gestionar modelos y variantes. Consultar [el recorrido de Catálogo](interfaz.md#bloque-catálogo-de-39)
para campos, filtros, reglas de SKU, confirmación de bajas y tratamiento de errores.
Las reposiciones y ajustes están disponibles en la pantalla Existencias para el personal.
