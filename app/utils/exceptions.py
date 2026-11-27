from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from app.utils.logger import log_http_error


class ResourceNotFoundError(Exception):
    """El recurso solicitado no existe."""


class ResourceConflictError(Exception):
    """La operación entra en conflicto con los datos existentes."""


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(ResourceNotFoundError)
    async def handle_not_found(
        request: Request,
        error: ResourceNotFoundError,
    ) -> JSONResponse:
        log_http_error(request, 404, "Recurso inexistente")
        return JSONResponse(
            status_code=404,
            content={"detail": str(error)},
        )

    @app.exception_handler(ResourceConflictError)
    async def handle_conflict(
        request: Request,
        error: ResourceConflictError,
    ) -> JSONResponse:
        log_http_error(request, 409, "Conflicto de operación")
        return JSONResponse(
            status_code=409,
            content={"detail": str(error)},
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request,
        error: RequestValidationError,
    ) -> JSONResponse:
        log_http_error(request, 422, "Validación rechazada")
        details = [
            {
                "loc": list(issue["loc"]),
                "msg": "Valor de entrada no válido",
                "type": issue["type"],
            }
            for issue in error.errors()
        ]
        return JSONResponse(status_code=422, content={"detail": details})

    @app.exception_handler(IntegrityError)
    async def handle_integrity_error(
        request: Request,
        error: IntegrityError,
    ) -> JSONResponse:
        responses = {
            "23505": (409, "Ya existe un registro con esos datos"),
            "23503": (409, "La operación entra en conflicto con registros relacionados"),
            "23514": (422, "Los datos incumplen una regla de validación"),
            "23502": (422, "Faltan datos obligatorios"),
        }
        status_code, detail = responses.get(
            getattr(error.orig, "sqlstate", None),
            (500, "Error interno del servidor"),
        )
        log_http_error(request, status_code, "Restricción de datos")
        return JSONResponse(status_code=status_code, content={"detail": detail})

    @app.exception_handler(Exception)
    async def handle_unexpected_error(
        request: Request,
        error: Exception,
    ) -> JSONResponse:
        log_http_error(request, 500, "Fallo inesperado")
        return JSONResponse(
            status_code=500,
            content={"detail": "Error interno del servidor"},
        )
