import logging

from fastapi import Request


class SafeServerErrorFilter(logging.Filter):
    """Protege los detalles internos de los tracebacks del servidor ASGI."""

    def filter(self, record: logging.LogRecord) -> bool:
        if record.exc_info or record.stack_info:
            record.msg = "Fallo interno del servidor ASGI"
            record.args = ()
            record.exc_info = None
            record.exc_text = None
            record.stack_info = None
        elif "WebSocket" in str(record.msg):
            # Uvicorn registra algunos handshakes en error, no en access.
            # No conservar rutas que un cliente haya enviado con parámetros.
            record.msg = "Actividad WebSocket del servidor"
            record.args = ()
        return True


def configure_logging(level: int = logging.INFO) -> logging.Logger:
    logger = logging.getLogger("phrenetic")
    logger.setLevel(level)
    logger.propagate = False

    if not any(item.name == "phrenetic.console" for item in logger.handlers):
        handler = logging.StreamHandler()
        handler.set_name("phrenetic.console")
        handler.setFormatter(
            logging.Formatter(
                "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
            )
        )
        logger.addHandler(handler)

    server_logger = logging.getLogger("uvicorn.error")
    if not any(isinstance(item, SafeServerErrorFilter) for item in server_logger.filters):
        server_logger.addFilter(SafeServerErrorFilter())
    logging.getLogger("uvicorn.access").disabled = True

    return logger


def log_http_error(request: Request, status_code: int, event: str) -> None:
    route = request.scope.get("route")
    route_template = getattr(route, "path", "sin ruta")
    level = logging.ERROR if status_code >= 500 else logging.WARNING
    logging.getLogger("phrenetic").log(
        level,
        "%s | HTTP %s | ruta=%s",
        event,
        status_code,
        route_template,
    )
