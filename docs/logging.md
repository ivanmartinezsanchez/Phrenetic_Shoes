# Registro de la aplicación

## Configuración

El registro de Phrenetic usa logging, incluido en Python.
app/utils/logger.py contiene configure_logging. app/main.py lo configura
al iniciar la aplicación mediante lifespan.

Los mensajes se escriben en la terminal por stderr y tienen este formato:

~~~text
2026-11-28 ... | INFO | phrenetic | Aplicación iniciada
~~~

El nivel por defecto es INFO. configure_logging recibe un nivel de logging
cuando se necesita cambiar el umbral. Por ejemplo configure_logging(logging.WARNING)
muestra advertencias y errores.

La aplicación utiliza un manejador propio llamado phrenetic.console.
Repetir la configuración conserva un único manejador con ese nombre.
propagate=False evita repetir los eventos en los manejadores de los loggers padre.

## Eventos actuales

| Evento | Nivel |
|---|---|
| Aplicación iniciada o detenida | INFO |
| Recurso inexistente, conflicto o validación rechazada | WARNING |
| Restricción de datos que devuelve 409 o 422 | WARNING |
| Fallo inesperado o restricción sin clasificación prevista | ERROR |

Los errores se registran desde los manejadores HTTP. Por ejemplo:

~~~text
... | WARNING | phrenetic | Recurso inexistente | HTTP 404 | ruta=/clientes/{cliente_id}
~~~

log_http_error utiliza la plantilla registrada de la ruta. El identificador
concreto, parámetros de consulta, cabeceras, cookies y cuerpo de la petición
quedan fuera del evento. El mensaje es una categoría fija de la operación.
Los mensajes de las excepciones y sus parámetros SQL quedan fuera del registro.

El registro de acceso de uvicorn.access se desactiva para evitar copiar la URL
con sus valores a otra salida. Los tracebacks del logger uvicorn.error se
sustituyen por el mensaje Fallo interno del servidor ASGI mediante un filtro.

## Añadir eventos de una funcionalidad

En las próximas historias, registrar el resultado relevante con mensajes
comerciales de evento, por ejemplo:

~~~python
import logging

logger = logging.getLogger("phrenetic")
logger.info("Cliente registrado")
~~~

Para operaciones de escritura, emitir el mensaje de éxito después de confirmar
la transacción. Los datos personales, credenciales, tokens y objetos de petición
se mantienen fuera de los argumentos del mensaje.

## Comprobar el registro

Desde la raíz con el entorno activado:

~~~bash
python -m pytest app/tests -q
python -m uvicorn app.main:app --reload --port 8010
~~~

Al iniciar aparece Aplicación iniciada. Al pulsar Ctrl+C aparece Aplicación detenida.

app/tests/test_logging.py comprueba el formato, el nivel, la configuración repetida,
inicio y parada, rutas normalizadas y ausencia de valores privados en los errores
404, 409, 422 y 500. También comprueba la protección del traceback del servidor.
