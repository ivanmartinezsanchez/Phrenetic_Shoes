"""Registro de cuentas de cliente con ficha comercial en una transacción."""

import logging
import secrets

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.config.settings import JWTSettings
from app.modelos import Cliente, Usuario
from app.schemas.auth import RegistroCreate, TokenRead
from app.utils.exceptions import ResourceConflictError
from app.utils.passwords import hash_password, verify_password
from app.utils.tokens import create_access_token

logger = logging.getLogger("phrenetic")
REGISTRATION_CONFLICT = "No se puede completar el registro con esos datos"


def register_customer(session: Session, data: RegistroCreate) -> Usuario:
    try:
        existing_customer = session.scalar(select(Cliente.id).where(Cliente.email == data.email))
        existing_user = session.scalar(select(Usuario.id).where(Usuario.email == data.email))
        if existing_customer is not None or existing_user is not None:
            raise ResourceConflictError(REGISTRATION_CONFLICT)

        password_hash = hash_password(data.password.get_secret_value())
        customer = Cliente(**data.model_dump(exclude={"password"}))
        user = Usuario(
            nombre=data.nombre, email=str(data.email), password_hash=password_hash,
            rol="cliente", cliente=customer,
        )
        session.add(user)
        session.commit()
    except IntegrityError as error:
        session.rollback()
        if getattr(error.orig, "sqlstate", None) == "23505":
            # La base también protege frente a registros simultáneos.
            raise ResourceConflictError(REGISTRATION_CONFLICT) from None
        raise
    except Exception:
        session.rollback()
        raise
    logger.info("Cuenta de cliente registrada")
    return user


# Comparar también una contraseña contra un hash cuando no existe la cuenta.
# Se genera al cargar el módulo y no representa una cuenta ni una clave fija.
_DUMMY_PASSWORD_HASH = hash_password(secrets.token_urlsafe(32))


class InvalidCredentialsError(Exception):
    pass


def login_user(session: Session, email: str, password: str, settings: JWTSettings) -> TokenRead:
    user = session.scalar(
        select(Usuario).where(Usuario.email == email.strip().lower())
        .options(joinedload(Usuario.cliente)).execution_options(populate_existing=True)
    )
    password_hash = user.password_hash if user is not None else _DUMMY_PASSWORD_HASH
    valid_password = verify_password(password, password_hash)
    if not valid_password or user is None or not user.activo:
        raise InvalidCredentialsError
    if user.rol == "cliente" and (user.cliente is None or not user.cliente.activo):
        raise InvalidCredentialsError
    response = TokenRead(
        access_token=create_access_token(user.id, settings=settings),
        expires_in=settings.JWT_ACCESS_TOKEN_MINUTES * 60,
    )
    logger.info("Sesión iniciada")
    return response
