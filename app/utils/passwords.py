"""Protección de contraseñas; ninguna función registra sus argumentos."""

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from argon2.low_level import Type

_hasher = PasswordHasher(type=Type.ID)


def hash_password(password: str) -> str:
    if (
        not isinstance(password, str)
        or not 15 <= len(password) <= 128
        or not password.strip()
        or "\x00" in password
    ):
        raise ValueError("La contraseña debe tener entre 15 y 128 caracteres, sin carácter nulo ni solo espacios")
    # La biblioteca genera una sal aleatoria para cada hash.
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    if not isinstance(password, str) or not 1 <= len(password) <= 128:
        return False
    if not isinstance(password_hash, str) or not password_hash.startswith("$argon2id$"):
        return False
    try:
        return _hasher.verify(password_hash, password)
    except (InvalidHashError, VerificationError):
        return False
