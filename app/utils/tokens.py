"""Creación y validación de tokens de acceso, sin acceso a PostgreSQL."""

from datetime import datetime, timezone
import re

import jwt
from jwt.exceptions import InvalidTokenError

from app.config.settings import JWTSettings

ALGORITHM = "HS256"
MAX_USER_ID = 9223372036854775807


class InvalidAccessTokenError(ValueError):
    """Token no válido; la capa HTTP lo traducirá a 401."""


def create_access_token(user_id: int, *, settings: JWTSettings | None = None) -> str:
    if type(user_id) is not int or not 1 <= user_id <= MAX_USER_ID:
        raise ValueError("El ID del usuario debe ser un entero positivo válido")
    configuration = settings if settings is not None else JWTSettings()
    issued_at = int(datetime.now(timezone.utc).timestamp())
    payload = {
        "sub": str(user_id),
        "iat": issued_at,
        "exp": issued_at + configuration.JWT_ACCESS_TOKEN_MINUTES * 60,
    }
    return jwt.encode(
        payload, configuration.JWT_SECRET_KEY.get_secret_value(), algorithm=ALGORITHM
    )


def decode_access_token(token: str, *, settings: JWTSettings | None = None) -> int:
    if not isinstance(token, str) or not token:
        raise InvalidAccessTokenError("Token de acceso no válido")
    configuration = settings if settings is not None else JWTSettings()
    try:
        payload = jwt.decode(
            token,
            configuration.JWT_SECRET_KEY.get_secret_value(),
            algorithms=[ALGORITHM],
            options={"require": ["sub", "iat", "exp"]},
        )
        subject = payload["sub"]
        if not isinstance(subject, str) or re.fullmatch(r"[1-9][0-9]{0,18}", subject) is None:
            raise InvalidAccessTokenError
        user_id = int(subject)
        if user_id > MAX_USER_ID:
            raise InvalidAccessTokenError
        if type(payload["iat"]) is not int or type(payload["exp"]) is not int:
            raise InvalidAccessTokenError
        if payload["exp"] <= payload["iat"]:
            raise InvalidAccessTokenError
        return user_id
    except (InvalidTokenError, ValueError, TypeError, OverflowError):
        # No devolver el token, la clave o el motivo interno al cliente.
        raise InvalidAccessTokenError("Token de acceso no válido") from None
