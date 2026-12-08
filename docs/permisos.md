# Permisos de acceso

## Protección implementada

Todas las rutas /clientes exigen una cuenta activa con rol admin u operador,
incluidas las consultas. También se exige ese permiso en POST, PUT y DELETE
de /productos, y en POST y DELETE de /variantes, incluidas reposiciones y ajustes.

El servidor obtiene la cuenta y el rol actuales de PostgreSQL a partir del token;
no toma el rol de parámetros enviados en una operación comercial. El registro
público sí permite elegir entre los tres roles por decisión del proyecto.
Un cambio de rol o una desactivación
se aplican en la siguiente petición aunque el token no haya caducado.

- 401: falta una sesión válida, el token no es válido o la cuenta está inactiva.
- 403: la cuenta está autenticada pero su rol no permite la operación.

GET /auth/me exige una sesión válida para cualquiera de los tres roles.
El registro, el inicio de sesión, /health y la documentación siguen accesibles
sin token. El inicio de sesión conserva su límite de intentos.

## Consultas del catálogo

GET /productos, GET /productos/{id}, GET /variantes/{id} y
GET /variantes/sku/{sku} exigen una sesión válida para los tres roles.
Administradores y operadores conservan la consulta de todos los registros.
Los clientes solo ven modelos activos con al menos una variante activa con
stock positivo; solo se devuelven esas variantes. Los filtros y la paginación
se aplican sobre ese conjunto autorizado. Un artículo no visible devuelve 404.
Intentar activo=false o disponible=false con rol cliente devuelve 403.

## Pedidos y exportación CSV

Todas las operaciones de pedidos exigen una sesión válida.

| Operación | admin / operador | cliente |
|---|---|---|
| Crear pedidos | Cualquier cliente activo | Solo su ficha comercial vinculada |
| Consultar listado y detalle | Todos | Solo propios |
| Exportar CSV | Todos | Solo propios |
| Completar y cancelar | Sí | No |

En POST /pedidos se conserva cliente_id como campo obligatorio. Para rol cliente,
debe coincidir con el cliente_id de GET /auth/me; el servidor verifica esa identidad
antes de crear el pedido o descontar stock. Enviar otro cliente devuelve 403.
No se toma el ID de usuario como ID de cliente: son identificadores distintos.

En listados y CSV, omitir cliente_id con rol cliente aplica automáticamente su
propio cliente_id. Enviar otro devuelve 403. El filtro de propiedad se aplica
en SQL antes del total, la paginación y la exportación. Los filtros de estado
y fechas se combinan con ese ámbito y no pueden ampliarlo.

GET /pedidos/{id} filtra por propietario en SQL para clientes. Tanto un ID ajeno
como uno inexistente devuelven el mismo 404. Los detalles conservan los precios
históricos y permiten consultar el pedido aunque su catálogo deje de estar
disponible. Una ficha comercial desactivada invalida el acceso de su cuenta.

La administración de cuentas no está implementada. El canal WebSocket aplica
la misma propiedad para pedidos; stock interno queda reservado al personal
y el aviso general de catálogo no contiene datos internos. Ver [WebSocket](websockets.md).

## Borrado definitivo de clientes

DELETE /clientes/{id}/definitivo?confirmacion=true exige administrador; operador
y cliente no pueden usarlo. La confirmación elimina la ficha y las dependencias
permitidas, incluida su cuenta de rol cliente vinculada. No elimina cuentas de
personal por coincidencia de correo y protege IvanMS. El rechazo o un error de
stock revierte la operación. Ver [Clientes](clientes.md#borrado-definitivo-administrador)
y el [manual de uso](manual-uso.md#3-clientes-administrador-u-operador).

## Pruebas

Ejecutar `python -m pytest app/tests/test_permissions.py -q` con la configuración
de la base exclusiva phrenetic_test. Las pruebas de rutas usan tokens ficticios
y comprueban cada operación interna sin sesión y con los tres roles.
Las pruebas comerciales usan staff_client para verificar las reglas de negocio
con una cuenta ficticia de administrador. Las pruebas de concurrencia aíslan
los bloqueos mediante una sustitución explícita del permiso; la autorización
real se comprueba por separado en test_permissions.py.
