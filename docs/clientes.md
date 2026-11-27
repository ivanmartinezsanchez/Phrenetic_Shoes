# Registrar clientes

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
