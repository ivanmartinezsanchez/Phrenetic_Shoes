"""Dependencias que utilizarán las rutas de FastAPI."""

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select

from sqlalchemy.orm import Session, joinedload

from app.config.settings import JWTSettings,MFASettings
from app.db.session import get_session_factory
from app.modelos import Usuario
from app.utils.logger import log_http_error
from app.utils.rate_limit import LoginRateLimiter
from app.utils.tokens import InvalidAccessTokenError, decode_access_token


def get_db() -> Iterator[Session]:
    """Entrega una sesión, revierte errores y libera sus recursos al terminar."""
    session = get_session_factory()()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_jwt_settings() -> JWTSettings:
    # Leer solo cuando se solicita autenticación; no afecta a comandos de datos.
    return JWTSettings()


_login_limiter = LoginRateLimiter()


def get_login_limiter() -> LoginRateLimiter:
    return _login_limiter


oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="auth/token", scheme_name="AccesoJWT", auto_error=False
)


def _authentication_error(request: Request) -> HTTPException:
    log_http_error(request, 401, "Autenticación rechazada")
    return HTTPException(
        status_code=401, detail="Credenciales no válidas",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    request: Request,
    token: Annotated[str | None, Depends(oauth2_scheme)],
    session: Annotated[Session, Depends(get_db)],
    settings: Annotated[JWTSettings, Depends(get_jwt_settings)],
) -> Usuario:
    if not token:
        raise _authentication_error(request)
    try:
        user_id = decode_access_token(token, settings=settings)
    except InvalidAccessTokenError:
        raise _authentication_error(request) from None
    user = session.scalar(
        select(Usuario).where(Usuario.id == user_id)
        .options(joinedload(Usuario.cliente)).execution_options(populate_existing=True)
    )
    from app.services.mfa import account_available
    from app.utils.tokens import has_mfa_proof
    if not account_available(user):
        raise _authentication_error(request)
    if user.rol == "cliente" and (user.cliente is None or not user.cliente.activo):
        raise _authentication_error(request)
    if user.rol=='admin' and MFASettings().MFA_REQUIRED and not has_mfa_proof(token,settings=settings):
        raise _authentication_error(request)
    return user


def require_staff(
    request: Request,
    user: Annotated[Usuario, Depends(get_current_user)],
) -> Usuario:
    """Permite operaciones internas solo a administradores y operadores activos."""
    if user.rol not in {"admin", "operador"}:
        log_http_error(request, 403, "Permiso insuficiente")
        raise HTTPException(status_code=403, detail="No tienes permiso para esta operación")
    return user


def require_admin(
    request: Request,
    user: Annotated[Usuario, Depends(get_current_user)],
) -> Usuario:
    """El borrado definitivo exige un administrador autenticado."""
    if user.rol != "admin":
        log_http_error(request, 403, "Permiso insuficiente")
        raise HTTPException(status_code=403, detail="Solo administradores")
    return user
