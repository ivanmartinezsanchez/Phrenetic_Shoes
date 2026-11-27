# Errores HTTP

## Respuestas comunes

app/utils/exceptions.py registra los manejadores mediante
register_exception_handlers(app), que se llama al crear la aplicación en app/main.py.

| Situación | HTTP | Respuesta |
|---|---|---|
| Recurso inexistente | 404 | detail con el mensaje comercial elegido por la operación. |
| Conflicto de negocio | 409 | detail con el mensaje comercial elegido por la operación. |
| Datos de entrada inválidos | 422 | detail con ubicación, mensaje genérico y tipo del error. |
| Error inesperado | 500 | detail con Error interno del servidor. |

Los servicios pueden lanzar ResourceNotFoundError y ResourceConflictError con
mensajes comprensibles para el usuario. El mensaje comercial se muestra en la
respuesta, por lo que debe describir el problema con información apropiada
para quien realiza la operación.

Ejemplo de un cliente inexistente:

~~~python
raise ResourceNotFoundError("El cliente no existe")
~~~

Respuesta HTTP 404:

~~~json
{"detail": "El cliente no existe"}
~~~

## Validación de entrada

FastAPI valida los cuerpos y parámetros declarados con Pydantic.
El manejador de RequestValidationError devuelve HTTP 422 y conserva los campos
loc, msg y type. loc permite encontrar el campo y type identifica la regla.
Los valores enviados en la petición y el contexto interno se omiten en la respuesta.

Ejemplo de una cantidad que debe ser mayor que cero:

~~~json
{
  "detail": [
    {
      "loc": ["body", "cantidad"],
      "msg": "Valor de entrada no válido",
      "type": "greater_than"
    }
  ]
}
~~~

## Restricciones PostgreSQL

IntegrityError se interpreta mediante SQLSTATE, que permanece estable aunque
cambie el idioma de PostgreSQL.

| SQLSTATE | Motivo | HTTP |
|---|---|---|
| 23505 | Valor único duplicado | 409 |
| 23503 | Conflicto con registros relacionados | 409 |
| 23514 | Incumplimiento de CHECK | 422 |
| 23502 | Dato obligatorio ausente | 422 |
| Otro código de integridad | Error sin clasificación prevista | 500 |

Las respuestas de integridad tienen mensajes genéricos. Se protege la sentencia
SQL, los parámetros y el texto interno que devuelve el controlador.

La lógica comercial comprueba los recursos antes de escribir. Por ejemplo,
solicitar un cliente inexistente genera ResourceNotFoundError. Un conflicto
referencial que detecte PostgreSQL durante la escritura se responde con 409.

## Transacciones

get_db en app/api/dependencies.py hace rollback si la petición falla y cierra
la sesión al terminar. La operación confirma su trabajo con un commit cuando
ha completado todas sus escrituras.

Esto permite que un pedido futuro guarde cabecera, detalles y stock dentro de
una transacción. Los manejadores HTTP convierten el error en una respuesta
después de la salida de la dependencia de sesión.

## Comprobar los errores

Desde la raíz, con el entorno activado y phrenetic_test preparada:

~~~bash
python -m pytest app/tests -q
~~~

app/tests/test_exceptions.py comprueba errores comerciales, validación de entrada,
JSON mal formado, integridad PostgreSQL, protección de detalles internos y
rollback real ante errores. Las rutas de ejemplo se crean en aplicaciones
temporales de las pruebas.

## Referencias

- [Manejo de errores de FastAPI](https://fastapi.tiangolo.com/tutorial/handling-errors/).
- [Códigos SQLSTATE de PostgreSQL](https://www.postgresql.org/docs/18/errcodes-appendix.html).
