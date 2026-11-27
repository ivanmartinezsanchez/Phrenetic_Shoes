from contextlib import redirect_stderr
from io import StringIO
import logging

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field
from psycopg.errors import UniqueViolation
from sqlalchemy.exc import IntegrityError

from app.main import app
from app.utils.exceptions import (
    ResourceConflictError,
    ResourceNotFoundError,
    register_exception_handlers,
)
from app.utils.logger import SafeServerErrorFilter, configure_logging


@pytest.fixture
def log_output():
    logger = logging.getLogger("phrenetic")
    server_logger = logging.getLogger("uvicorn.error")
    access_logger = logging.getLogger("uvicorn.access")
    previous_handlers = logger.handlers[:]
    previous_level = logger.level
    previous_propagate = logger.propagate
    previous_filters = server_logger.filters[:]
    previous_access_disabled = access_logger.disabled
    logger.handlers = []
    output = StringIO()
    with redirect_stderr(output):
        configured = configure_logging()
        try:
            yield configured, output
        finally:
            for handler in logger.handlers:
                handler.close()
            logger.handlers = previous_handlers
            logger.setLevel(previous_level)
            logger.propagate = previous_propagate
            server_logger.filters = previous_filters
            access_logger.disabled = previous_access_disabled
            output.close()


def test_configure_logging_is_idempotent(log_output):
    logger, output = log_output
    assert configure_logging() is logger
    assert configure_logging() is logger
    assert sum(item.name == "phrenetic.console" for item in logger.handlers) == 1
    logger.info("Mensaje operativo")
    assert output.getvalue().count("Mensaje operativo") == 1
    assert " | INFO | phrenetic | " in output.getvalue()
    filters = logging.getLogger("uvicorn.error").filters
    assert sum(isinstance(item, SafeServerErrorFilter) for item in filters) == 1


def test_configured_level_controls_messages(log_output):
    logger, output = log_output
    configure_logging(logging.WARNING)
    logger.info("Mensaje informativo")
    logger.warning("Aviso operativo")
    assert "Mensaje informativo" not in output.getvalue()
    assert "Aviso operativo" in output.getvalue()


def test_application_logs_startup_and_shutdown(log_output):
    _, output = log_output
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
    assert output.getvalue().count("Aplicación iniciada") == 1
    assert output.getvalue().count("Aplicación detenida") == 1


@pytest.mark.parametrize(
    "error_type, expected_status, expected_level",
    [
        (ResourceNotFoundError, 404, "WARNING"),
        (ResourceConflictError, 409, "WARNING"),
        (RuntimeError, 500, "ERROR"),
        (IntegrityError, 409, "WARNING"),
    ],
)
def test_error_logs_omit_private_data(
    log_output, error_type, expected_status, expected_level
):
    _, output = log_output
    application = FastAPI()
    register_exception_handlers(application)

    @application.post("/clientes/{cliente_id}")
    def fail(cliente_id: str):
        if error_type is IntegrityError:
            raise IntegrityError(
                "SQL privado",
                {"password": "clave_privada"},
                UniqueViolation("Detalle interno de PostgreSQL"),
            )
        raise error_type("Mensaje privado de la operación")

    with TestClient(application, raise_server_exceptions=False) as client:
        client.cookies.set("sesion", "cookie-privada")
        response = client.post(
            "/clientes/id-privado?email=ana-log@example.com",
            json={"password": "clave_privada", "telefono": "600123123"},
            headers={"Authorization": "Bearer token-privado"},
        )

    assert response.status_code == expected_status
    text = output.getvalue()
    assert f" | {expected_level} | phrenetic | " in text
    assert f"HTTP {expected_status} | ruta=/clientes/{{cliente_id}}" in text
    for private in (
        "id-privado", "ana-log@example.com", "clave_privada", "600123123",
        "token-privado", "cookie-privada", "SQL privado", "Mensaje privado",
        "Detalle interno",
    ):
        assert private not in text


class LoggedItem(BaseModel):
    cantidad: int = Field(gt=0)


def test_validation_logs_omit_input(log_output):
    _, output = log_output
    application = FastAPI()
    register_exception_handlers(application)

    @application.post("/validar")
    def validate(item: LoggedItem):
        return {"cantidad": item.cantidad}

    with TestClient(application) as client:
        response = client.post("/validar", json={"cantidad": "clave_privada"})

    assert response.status_code == 422
    assert "HTTP 422 | ruta=/validar" in output.getvalue()
    assert "clave_privada" not in output.getvalue()


def test_server_tracebacks_are_protected(log_output):
    _, output = log_output
    server_logger = logging.getLogger("uvicorn.error")
    handler = logging.StreamHandler(output)
    server_logger.addHandler(handler)
    previous_level = server_logger.level
    server_logger.setLevel(logging.ERROR)
    try:
        try:
            raise RuntimeError("password=clave_privada ana-log@example.com")
        except RuntimeError:
            server_logger.exception("Detalle privado %s", "SQL privado")
    finally:
        server_logger.removeHandler(handler)
        handler.close()
        server_logger.setLevel(previous_level)

    assert "Fallo interno del servidor ASGI" in output.getvalue()
    assert "clave_privada" not in output.getvalue()
    assert "ana-log@example.com" not in output.getvalue()
    assert "SQL privado" not in output.getvalue()
    assert "Traceback" not in output.getvalue()
    assert logging.getLogger("uvicorn.access").disabled is True
