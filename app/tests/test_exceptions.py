from uuid import uuid4

import pytest

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field
from psycopg.errors import (
    CheckViolation,
    ForeignKeyViolation,
    IntegrityConstraintViolation,
    NotNullViolation,
    UniqueViolation,
)
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.api import dependencies
from app.db.testing import verify_test_connection
from app.modelos import Cliente

from app.utils.exceptions import (
    ResourceConflictError,
    ResourceNotFoundError,
    register_exception_handlers,
)


@pytest.mark.parametrize(
    "error_type, expected_status",
    [
        (ResourceNotFoundError, 404),
        (ResourceConflictError, 409),
    ],
)
def test_resource_error_response(error_type, expected_status):
    application = FastAPI()
    register_exception_handlers(application)

    @application.get("/prueba-error")
    def raise_test_error():
        raise error_type("Mensaje de prueba")

    with TestClient(application) as client:
        response = client.get("/prueba-error")

    assert response.status_code == expected_status
    assert response.json() == {"detail": "Mensaje de prueba"}


def test_unexpected_error_returns_generic_response():
    application = FastAPI()
    register_exception_handlers(application)

    @application.get("/prueba-error")
    def raise_test_error():
        raise RuntimeError("Detalle privado de prueba")

    with TestClient(
        application,
        raise_server_exceptions=False,
    ) as client:
        response = client.get("/prueba-error")

    assert response.status_code == 500
    assert response.json() == {
        "detail": "Error interno del servidor"
    }
    assert "Detalle privado de prueba" not in response.text

class ValidatedItem(BaseModel):
    cantidad: int = Field(gt=0)


@pytest.mark.parametrize(
    "payload",
    [
        {"cantidad": "dato_privado", "password": "clave_ficticia"},
        {"cantidad": 0, "password": "clave_ficticia"},
        {"password": "clave_ficticia"},
    ],
)
def test_invalid_input_returns_safe_validation_details(payload):
    application = FastAPI()
    register_exception_handlers(application)

    @application.post("/prueba-validacion")
    def validate_item(item: ValidatedItem):
        return {"cantidad": item.cantidad}

    with TestClient(application) as client:
        response = client.post("/prueba-validacion", json=payload)
        valid_response = client.post("/prueba-validacion", json={"cantidad": 2})

    assert response.status_code == 422
    for issue in response.json()["detail"]:
        assert set(issue) == {"loc", "msg", "type"}
        assert issue["loc"] == ["body", "cantidad"]
    assert "dato_privado" not in response.text
    assert "clave_ficticia" not in response.text
    assert valid_response.status_code == 200
    assert valid_response.json() == {"cantidad": 2}


def test_malformed_json_returns_validation_error():
    application = FastAPI()
    register_exception_handlers(application)

    @application.post("/prueba-validacion")
    def validate_item(item: ValidatedItem):
        return {"cantidad": item.cantidad}

    with TestClient(application) as client:
        response = client.post(
            "/prueba-validacion",
            content='{"cantidad": "dato_privado"',
            headers={"Content-Type": "application/json"},
        )

    assert response.status_code == 422
    assert response.json()["detail"][0]["type"] == "json_invalid"
    assert "dato_privado" not in response.text


@pytest.mark.parametrize(
    "original_error, expected_status",
    [
        (UniqueViolation, 409),
        (ForeignKeyViolation, 409),
        (CheckViolation, 422),
        (NotNullViolation, 422),
        (IntegrityConstraintViolation, 500),
    ],
)
def test_database_errors_return_safe_responses(original_error, expected_status):
    application = FastAPI()
    register_exception_handlers(application)

    @application.get("/prueba-integridad")
    def raise_database_error():
        raise IntegrityError(
            "SQL privado",
            {"password": "clave_ficticia"},
            original_error("Detalle privado de PostgreSQL"),
        )

    with TestClient(application, raise_server_exceptions=False) as client:
        response = client.get("/prueba-integridad")

    assert response.status_code == expected_status
    assert set(response.json()) == {"detail"}
    assert "SQL privado" not in response.text
    assert "clave_ficticia" not in response.text
    assert "Detalle privado" not in response.text


@pytest.mark.parametrize(
    "error_type, expected_status",
    [
        (ResourceNotFoundError, 404),
        (ResourceConflictError, 409),
        (RuntimeError, 500),
        (None, 409),
    ],
)
def test_failed_request_reverts_database_changes(
    test_engine, monkeypatch, error_type, expected_status
):
    application = FastAPI()
    register_exception_handlers(application)
    email = f"rollback-{uuid4()}@example.com"

    with test_engine.connect() as connection:
        with connection.begin() as transaction:
            verify_test_connection(connection)
            factory = sessionmaker(
                bind=connection, join_transaction_mode="create_savepoint"
            )
            monkeypatch.setattr(dependencies, "get_session_factory", lambda: factory)

            @application.post("/prueba-rollback")
            def fail_after_insert(db: Session = Depends(dependencies.get_db)):
                db.add(Cliente(nombre="Cliente ficticio", email=email))
                db.flush()
                if error_type is None:
                    db.add(Cliente(nombre="Duplicado ficticio", email=email))
                    db.flush()
                else:
                    raise error_type("Operación de prueba")

            with TestClient(application, raise_server_exceptions=False) as client:
                response = client.post("/prueba-rollback")

            assert response.status_code == expected_status
            assert transaction.is_active
            count = connection.scalar(
                select(func.count()).select_from(Cliente).where(Cliente.email == email)
            )
            assert count == 0
            assert connection.scalar(text("SELECT 1")) == 1
