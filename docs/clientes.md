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
- app/services/clientes.py crea el modelo, confirma la transacción y registra el éxito.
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
