# Referencia y recorrido de Swagger

## Abrir la documentación

Desde la raíz, con la configuración local preparada:

```bash
.venv/Scripts/python.exe -m uvicorn app.main:app --reload --port 8011
```

Abrir http://127.0.0.1:8011/docs. OpenAPI se publica en
http://127.0.0.1:8011/openapi.json. Try it out permite editar parámetros y cuerpos;
Execute envía la petición. El código que importa es Server response > Code:
la tabla Responses también muestra códigos posibles que todavía no han ocurrido.

Las operaciones de escritura persisten en la base configurada. Para practicar,
usar datos ficticios y anotar los IDs devueltos. Los IDs de los ejemplos siguientes
son ilustrativos: sustituirlos por los de tu base. No se exige que sean consecutivos.
Cada alta y cada operación de stock debe ejecutarse una sola vez, salvo al probar
explícitamente una repetición.

Hay 26 operaciones publicadas: 23 de sistema y negocio y 3 de autenticación.

## Acceso a operaciones internas

Para gestionar clientes, crear, modificar o desactivar productos y variantes,
o reponer y ajustar stock, iniciar sesión en POST /auth/token con una cuenta
admin u operador y pegar el token en Authorize. Una cuenta registrada mediante
POST /auth/registro tiene rol cliente y no permite estas operaciones.

Las consultas del catálogo requieren sesión; los clientes solo ven artículos
activos con existencias. Pedidos y CSV se limitan al propietario para clientes; completar y cancelar
requiere rol admin u operador. Ver [permisos](permisos.md).

## Entradas de ejemplo

Swagger rellena estos cuerpos desde los esquemas. No enviar ID, activo, SKU,
estado ni importes calculados en las altas.

Cliente (POST y PUT):

```json
{"nombre":"Ana Ejemplo","email":"ana.nueva@example.com","telefono":"+34 600 000 000"}
```

El correo debe estar libre para una nueva alta. PUT sustituye nombre, correo y
teléfono; omitir teléfono lo deja en null.

Modelo (POST y PUT):

```json
{"nombre":"CristianVarela","precio":"49.90","marca":"Phrenetic","descripcion":"Modelo de calzado."}
```

PUT sustituye esos cuatro campos; omitir marca o descripción las deja en null.
Solo se puede renombrar un modelo que aún no tenga variantes. Los nombres no son
únicos, pero el SKU sí lo es: evitar duplicar modelos para crear el mismo código.

Variante:

```json
{"producto_id":1,"talla":"38","color":"rojo","stock":5}
```

Elegir un modelo activo y una combinación libre, incluso respecto de variantes
inactivas. El generador solo reconoce CristianVarela, WaveSound y MonicaOsmo.

Reposición:

```json
{"cantidad":3}
```

Ajuste:

```json
{"cantidad":-2}
```

Pedido:

```json
{"cliente_id":1,"lineas":[{"variante_id":1,"cantidad":2}]}
```

Cliente y catálogo deben estar activos y disponer de stock. Los enteros de
variantes, cantidades y pedidos deben ser números JSON enteros. Los importes
se recomiendan como texto decimal. Los precios de pedidos proceden del servidor.

## Cuentas de acceso y alcance actual

La estructura y el administrador local se explican en [usuarios](usuarios.md).
Registro, login y consulta de cuenta están disponibles: seguir
[autenticación](autenticacion.md) para usar Authorize en Swagger. Solo /auth/me
requiere token en esta etapa; los permisos comerciales corresponden a #34.

## Todas las operaciones actuales

Los ejemplos presuponen IDs existentes. En rutas con parámetros, Swagger muestra
un campo por cada valor. Las bajas, completar y cancelar no necesitan cuerpo.

| Método y ruta | Ejemplo de uso | Éxito y errores principales |
|---|---|---|
| POST /auth/registro | Nombre, correo, teléfono opcional y password, en JSON. | 201 cuenta y ficha; 409 correo ocupado; 422 entrada. |
| POST /auth/token | Formulario username=correo y password=contraseña. | 200 token; 401 credenciales; 422 formulario; 429 límite. |
| GET /auth/me | Authorize o cabecera `Authorization: Bearer <token>`. | 200 cuenta pública; 401 token o cuenta no disponible. |
| GET /health | Execute sin parámetros. | 200, {"status":"ok"}; comprueba la aplicación. |
| POST /clientes | Cuerpo Cliente. | 201; 409 correo duplicado; 422 datos inválidos. |
| GET /clientes | limit=20, offset=0, activo=true. | 200 con items, total, limit, offset; 422 parámetros. |
| GET /clientes/{cliente_id} | cliente_id=1. | 200; 404 inexistente; 422 ID. |
| PUT /clientes/{cliente_id} | cliente_id=1 y cuerpo Cliente. | 200; 404 inexistente; 409 correo; 422 entrada. |
| DELETE /clientes/{cliente_id} | cliente_id=1. | 200 y activo=false; repetición 200; 404/422. |
| POST /productos | Cuerpo Modelo. | 201; 422 entrada. |
| GET /productos | modelo=CristianVarela, talla=38, color=rojo, disponible=true, limit=20, offset=0. | 200 con página; 422 filtros. |
| GET /productos/{producto_id} | producto_id=1. | 200 con variantes; 404/422. |
| PUT /productos/{producto_id} | producto_id=1 y cuerpo Modelo. | 200; 409 renombrado con variantes; 404/422. |
| DELETE /productos/{producto_id} | producto_id=1. | 200 y activo=false; repetición 200; 404/422. |
| POST /variantes | Cuerpo Variante. | 201 y SKU generado; 404 modelo; 409 duplicado/inactivo/sin código; 422 entrada. |
| GET /variantes/{variante_id} | variante_id=1. | 200; 404/422. |
| GET /variantes/sku/{sku} | sku=VAR-38-ROJ, respetando mayúsculas. | 200; 404 sin coincidencia; 422 longitud o carácter inválido. |
| DELETE /variantes/{variante_id} | variante_id=1. | 200 y activo=false; repetición 200; 404/422. |
| POST /variantes/{variante_id}/reposiciones | variante_id=1 y cuerpo Reposición. | 200; 409 desbordamiento; 404/422. |
| POST /variantes/{variante_id}/ajustes | variante_id=1 y cuerpo Ajuste. | 200; 409 resultado negativo o excesivo; 404/422. |
| POST /pedidos | Cuerpo Pedido. | 201 y estado pendiente; 404 referencias; 409 stock/inactivos; 422 entrada. |
| GET /pedidos | cliente_id=1, estado=pendiente, limit=20, offset=0. | 200 con página; 422 filtros. |
| GET /pedidos/{pedido_id} | pedido_id=1. | 200 con cliente, variantes e importes; 404/422. |
| POST /pedidos/{pedido_id}/completar | pedido_id pendiente. | 200 y completado; 409 estado, incluida repetición; 404/422. |
| POST /pedidos/{pedido_id}/cancelar | pedido_id pendiente. | 200 y cancelado, devuelve stock una vez; 409 estado/límite, incluida repetición; 404/422. |
| GET /pedidos/exportar.csv | cliente_id=1, estado=cancelado. | 200 y descarga CSV, cabecera si vacío; 422 filtros. |

Todas pueden devolver 500 ante un fallo interno; la respuesta es genérica y las
sesiones revierten los cambios al fallar. Consultar [errores HTTP](errores-http.md).
Un listado sin resultados devuelve 200 con items=[]; no produce 404.

## Fechas, páginas e importes

GET /pedidos y la descarga admiten desde y hasta con hora y zona, por ejemplo
2026-11-28T00:00:00+01:00 y 2026-11-28T23:59:59.999999+01:00. Extremos inclusivos;
rangos invertidos y fechas sin zona devuelven 422. Swagger codifica el signo +.

Las páginas admiten limit de 1 a 100 y offset no negativo. total cuenta las
coincidencias antes de paginar. Clientes y modelos se ordenan por ID ascendente;
pedidos por fecha e ID descendentes. El CSV exporta todas las coincidencias,
sin limit ni offset. Usa UTF-8 con BOM, coma y total con punto decimal.

Una variante está disponible si tiene stock positivo y ella y su modelo están
activos. Los filtros de talla, color y disponibilidad del catálogo deben coincidir
en una misma variante. Sin esos filtros se incluyen modelos sin variantes.

El precio de un modelo es común a sus variantes. En pedidos se guarda el precio
histórico por línea. subtotal=cantidad*precio_unitario y total=suma de subtotales.
Se devuelven como cadenas con dos decimales, en EUR con IVA incluido. Cliente y
stock de variantes en las consultas de pedidos reflejan sus valores actuales.

## Recorrido práctico completo

1. GET /health y GET /productos: comprobar aplicación y base. Para probar autenticación, seguir el recorrido de registro, login y /auth/me de [esta guía](autenticacion.md).
2. POST /clientes con un correo ficticio libre. Anotar el ID del cliente.
3. Elegir un modelo activo y una talla/color libres. Si se crea un modelo nuevo,
   usar uno de los tres nombres reconocidos y evitar colisiones de SKU existentes.
4. POST /variantes con stock=5. Anotar ID y SKU. Comprobar por ID y por SKU.
5. Reponer 3: quedan 8. Ajustar -2: quedan 6.
6. Crear un pedido de 2 unidades: queda pendiente y el stock baja a 4. Si el
   precio es 49.90, subtotal y total son 99.80. Anotar el ID del pedido.
7. Consultarlo por ID y listado; completar ese pedido. El stock sigue en 4.
8. Crear otro pedido de 2 unidades: quedan 2. Cancelarlo: vuelven a quedar 4.
9. Filtrar estado=cancelado y exportar CSV con los mismos filtros.
10. Solo para probar bajas, desactivar la variante, el modelo y el cliente de
    prueba al terminar. Las ventas siguen consultables. No hay reactivación en esta versión.

Completar y cancelar son salidas distintas desde pendiente: un pedido completado
no se puede cancelar. Repetir una creación o una reposición genera otro cambio;
no reintentar automáticamente si se pierde la respuesta.

## Otros documentos

- [Instalación](../README.md), [PostgreSQL](../database/README.md) y [tests](pruebas.md).
- [Clientes](clientes.md), [modelos](productos.md), [variantes y stock](variantes.md), [pedidos y CSV](pedidos.md).
- [Diagrama y diccionario](modelo-datos/README.md) y [HTML responsive](modelo-datos/modelo-zapateria.html).
- [Tablero](https://github.com/users/ivanmartinezsanchez/projects/3).


## Caché opcional del listado

GET /productos puede reutilizar respuestas por usuario, rol, filtros y página
durante 30 segundos. Se comprueban sesión y permisos en cada petición.
Los cambios confirmados de catálogo o stock invalidan la generación compartida.
Ante fallos de Redis se consulta PostgreSQL; las compras comprueban siempre
stock y precios reales. Ver [configuración y límites](cache.md).


El canal opcional /ws/eventos autentica el primer mensaje y aplica permisos
por rol y propietario. No recibe tokens por URL ni aparece en Swagger.
Ver [la guía de WebSocket](websockets.md).
