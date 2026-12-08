# Clientes

## Preparación

Arrancar Phrenetic desde la raíz con el entorno activado:

~~~bash
python -m uvicorn app.main:app --reload --port 8010
~~~

Abrir http://127.0.0.1:8010/docs y desplegar POST /clientes.

## Datos de entrada

| Campo | Regla |
|---|---|
| nombre | Obligatorio, de 1 a 120 caracteres después de quitar espacios exteriores. |
| email | Obligatorio, formato de correo válido y hasta 254 caracteres. Se normaliza en minúsculas. |
| telefono | Opcional. Omitirlo o enviar null. Si se envía texto, entre 1 y 30 caracteres después de quitar espacios exteriores. |

Los campos id y activo los determina el servidor. Los campos adicionales
enviados por el cliente producen 422.
Nombre y teléfono rechazan el carácter nulo, que PostgreSQL no puede almacenar.

## Ejemplo en Swagger

Pulsar Try it out, introducir estos datos y pulsar Execute:

~~~json
{
  "nombre": "Ana Ejemplo",
  "email": "ana.nueva@example.com"
}
~~~

El resultado esperado es HTTP 201 con el id generado, el nombre, el correo
normalizado, telefono null y activo true. Los identificadores pueden tener
saltos y su valor depende de las inserciones anteriores.

Para añadir teléfono:

~~~json
{
  "nombre": "Luis Ejemplo",
  "email": "luis.nuevo@example.com",
  "telefono": "+34 600 000 000"
}
~~~

La operación guarda el registro en la base configurada, phrenetic_dev en desarrollo.
Usar datos ficticios para estas comprobaciones.

## Respuestas

| HTTP | Significado |
|---|---|
| 201 | Cliente guardado. |
| 409 | El correo normalizado ya existe. |
| 422 | Faltan campos, formato incorrecto, límites inválidos o campos adicionales. |
| 500 | Fallo interno con mensaje genérico. |

Repetir el mismo correo, incluso con espacios exteriores o mayúsculas,
devuelve 409. El registro anterior conserva sus datos.
La sesión se revierte ante un fallo y permite atender la siguiente petición.

## Cómo se organiza el código

- app/schemas/cliente.py valida la entrada y define los campos de salida.
- app/services/clientes.py implementa las altas, consultas, actualizaciones y bajas lógicas.
- app/api/clientes.py define POST /clientes y su respuesta 201.
- app/api/routes.py reúne las rutas que se incorporan desde app/main.py.
- Los errores comunes y la sesión se reutilizan de la infraestructura del proyecto.

El evento de éxito se registra como Cliente registrado después de commit.
El mensaje mantiene fuera del registro los valores personales del cliente.

## Pruebas

~~~bash
python -m app.db.prepare_tests
python -m pytest app/tests -q
~~~

app/tests/test_clientes.py comprueba altas con teléfono omitido, null o texto,
normalización, persistencia, límites de longitud, correo duplicado y recuperación
de la sesión, datos inválidos, campos adicionales y documentación OpenAPI.
Todas las peticiones de esta suite utilizan phrenetic_test y revierten sus datos.

## Consultar clientes

En Swagger, desplegar GET /clientes y pulsar Try it out.
Los parámetros son opcionales:

| Parámetro | Valor por defecto | Regla |
|---|---|---|
| limit | 20 | Entre 1 y 100 registros por página. |
| offset | 0 | Número de coincidencias que se saltan, entre 0 y 9223372036854775807. |
| activo | Sin filtro | true para activos, false para inactivos. Omitir para incluir ambos. |

Los resultados se ordenan por ID ascendente.
La respuesta incluye items, total, limit y offset.
total cuenta todas las coincidencias del filtro, antes de aplicar la página.
Una lista vacía devuelve items vacío y total cero.
Una página posterior al último resultado conserva el total de coincidencias.

Ejemplos de consulta:

~~~text
GET /clientes?limit=2&offset=0
GET /clientes?limit=2&offset=2
GET /clientes?activo=true
GET /clientes?activo=false
~~~

Para avanzar de página, sumar limit a offset.
Los parámetros fuera de rango o con tipo incorrecto producen 422.

## Consultar un cliente por ID

Desplegar GET /clientes/{cliente_id} en Swagger.
Copiar un id del listado, introducirlo y pulsar Execute.
La respuesta 200 incluye id, nombre, email, telefono y activo.
Se pueden consultar clientes activos e inactivos.

El identificador debe ser entero positivo dentro del rango BIGINT de PostgreSQL.
Un ID válido que no exista devuelve 404 con El cliente no existe.
Un valor inválido produce 422.

Las consultas muestran los valores guardados. Esto permite revisar datos anteriores,
incluido un correo introducido por SQL con un formato que requiera corrección.
El alta sigue validando el formato del correo mediante ClienteCreate.

Las pruebas de consulta incluyen filtros, límites, orden, páginas vacías, total,
IDs inválidos e inexistentes y registros anteriores. Cada caso se aísla en
phrenetic_test.

## Actualizar un cliente

En Swagger, abrir PUT /clientes/{cliente_id}, pulsar Try it out e introducir
el identificador de un cliente ficticio que exista.

PUT sustituye los datos de contacto completos. Enviar nombre y correo en cada
petición. El teléfono puede incluirse, enviarse como null u omitirse.
Omitirlo lo deja vacío.

~~~json
{
  "nombre": "Cliente actualizado",
  "email": "cliente.actualizado@example.com",
  "telefono": "+34 699 000 000"
}
~~~

El resultado esperado es 200 con los datos guardados.
El correo se normaliza igual que en el alta. Puede conservarse el mismo correo
del cliente. Usar el correo de otro cliente produce 409 y revierte la operación
completa, incluido cualquier cambio de nombre o teléfono.
Los datos inválidos producen 422 y un ID inexistente produce 404.

El servidor controla id y activo. Se pueden corregir datos de contacto de un
cliente inactivo, que se sigue mostrando con activo=false.

## Desactivar un cliente

En Swagger, abrir DELETE /clientes/{cliente_id}, pulsar Try it out, introducir
el ID de un cliente ficticio y ejecutar.

La respuesta 200 devuelve el cliente con activo=false.
La fila conserva su relación con pedidos y detalles anteriores.
El stock de las variantes se gestiona en las operaciones de pedidos y existencias.

Repetir DELETE devuelve 200 con el cliente ya inactivo.
GET por ID permite seguir consultándolo, y el filtro activo=false lo incluye.
El correo permanece reservado por la restricción de unicidad.
Un ID inexistente produce 404.

Cada modificación válida se confirma en una transacción.
El evento Cliente actualizado se registra después de guardar.
Cliente desactivado se registra cuando se cambia el estado de activo a inactivo.

## Pruebas de modificación

La suite de clientes comprueba actualización con teléfono omitido, null o texto,
correo propio, correo duplicado y reversión de todos los campos, entrada inválida,
clientes activos e inactivos, repetición de la baja y conservación del historial.

~~~bash
python -m pytest app/tests -q
~~~

Las pruebas preparan clientes y pedidos ficticios en phrenetic_test y revierten
sus registros al terminar.

## Gestionar desde la interfaz web

Con la API en el puerto 8011, abrir http://127.0.0.1:8011/app/#clientes e
iniciar sesión con una cuenta admin u operador. Seleccionar Clientes si el
acceso devuelve primero a Inicio. Las cuentas cliente no tienen esta opción.

El listado permite filtrar estado y paginar. Nuevo cliente pide nombre y correo;
el teléfono puede dejarse vacío. Editar carga la ficha actual antes de guardar.
Un correo duplicado muestra un aviso sin sobrescribir la otra ficha.
Desactivar requiere confirmación y conserva los pedidos y la ficha histórica.
Si existe una cuenta vinculada, la desactivación impide su acceso. Las fichas inactivas muestran Reactivar, con confirmación previa. Ver [la guía de interfaz](interfaz.md) para
los mensajes de red, el alcance y las comprobaciones del bloque.

Reactivación: el personal puede pulsar Reactivar en una ficha inactiva y confirmar.
Se envía POST /clientes/{id}/reactivar; conserva datos e historial y no habilita
una cuenta de usuario desactivada por separado. Con filtro de inactivos, la ficha
reactivada deja de aparecer; cambiar a Activos o Todos para consultarla.

## Reactivar un cliente

POST /clientes/{cliente_id}/reactivar está reservado a administradores y operadores.
Devuelve 200 con activo=true; repetirlo mantiene el mismo cliente. Un ID inexistente
produce 404 y un ID inválido, 422. No requiere cuerpo JSON ni cambios de esquema.
La operación conserva nombre, correo, teléfono, pedidos y stock. Una cuenta
vinculada recupera acceso si sigue habilitada; no modifica usuarios.activo.


## Borrado definitivo (administrador)

En Clientes se conserva Desactivar/Reactivar. Solo el administrador ve Borrar
definitivamente. El diálogo identifica la ficha y avisa de que se eliminarán
su cuenta de acceso de rol cliente, todos sus pedidos, detalles y avisos de PostgreSQL, sin posibilidad de deshacer.
Un correo ya enviado no se puede retirar del buzón.

La API es `DELETE /clientes/{id}/definitivo?confirmacion=true`. Exige JWT válido
de administrador (con MFA cuando esté habilitado), incluso si se llama sin interfaz.
Devuelve el ID y el número de pedidos eliminados. Sin confirmación responde 422;
sin permiso 403; cliente inexistente 404. Una repetición tras el éxito responde
404 y no vuelve a devolver stock.

Los pedidos pendientes devuelven sus unidades; completados y cancelados no.
El borrado y la devolución se confirman juntos. Si una devolución supera el
máximo de stock o hay un aviso en envío, responde 409 sin
cambios. La cuenta cliente vinculada y sus desafíos MFA se borran en la misma transacción;
sus tokens dejan de funcionar al no existir ya la cuenta. Las cuentas de
administrador y operador, incluido IvanMS, se conservan. Desactivar sigue
siendo la alternativa que conserva cuenta e historial.
Los avisos que aún no se enviaban se eliminan con el pedido.
Actualizar otros listados abiertos de clientes/pedidos tras el borrado.

### Permisos del rol PostgreSQL de la API

El rol cloud limitado necesita DELETE exclusivamente sobre clientes, pedidos,
detalles_pedido, notificaciones, usuarios y desafios_mfa. También necesita UPDATE únicamente de la columna estado de notificaciones
para poder bloquear sus filas durante la comprobación de envíos; el servicio
no modifica ese estado al borrar. El trabajador de correo conserva sus permisos.
El servicio solo elimina la cuenta de rol cliente vinculada a la ficha elegida.
No concede cambios de estructura. Preparar este
GRANT como propietario antes de desplegar esta función (no se ejecuta al arrancar):

```sql
GRANT DELETE ON TABLE public.clientes, public.pedidos,
   public.detalles_pedido, public.notificaciones,
   public.usuarios, public.desafios_mfa TO phrenetic_api;
GRANT UPDATE (estado) ON public.notificaciones TO phrenetic_api;
```

Esta preparación local no aplica el permiso ni borra datos de producción.

Validación de la primera versión: 298 pruebas de clientes, borrado, autenticación, pedidos y contrato del frontend
pasaron en phrenetic_test, con rollback exterior y correos desactivados.
Prueba visual de la primera versión completada en navegador real contra phrenetic_test:
administrador con botón, operador sin botón, cancelar conserva la ficha,
confirmar elimina la ficha ficticia y su pedido. Diálogo legible en pantalla
estrecha. Al cerrar la instancia se revirtió la transacción exterior y se
comprobó que no quedaran las cuentas temporales. La devolución de stock se
verificó en las pruebas automatizadas; no se modificó la tienda publicada.


### Ampliación: borrar también la cuenta cliente vinculada

Se verificaron 280 pruebas de clientes, borrado, autenticación, pedidos y
recorrido Swagger en phrenetic_test. Los casos nuevos comprueban eliminación
de cuenta y desafíos, rechazo del token antiguo, conservación de otras cuentas
y administradores, y reversión completa si la devolución de stock no es válida.
La ampliación se integró en la [PR #95](https://github.com/ivanmartinezsanchez/Phrenetic_Shoes/pull/95);
la revisión publicada se registró el 7 de diciembre en las
[evidencias cloud](despliegue-evidencias.md). En otra instalación, añadir los
permisos DELETE sobre usuarios y desafios_mfa al preparar el rol de la API;
el arranque no concede esos permisos.
