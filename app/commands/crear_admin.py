"""Crear una cuenta administradora mediante entrada interactiva local."""

from getpass import GetPassWarning, getpass
import sys
from typing import Annotated
import warnings

from argon2.exceptions import HashingError
from pydantic import BaseModel, EmailStr, Field, StringConstraints, ValidationError, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.config.settings import Settings
from app.db.session import get_session_factory
from app.modelos import Usuario
from app.utils.passwords import hash_password


class _AdminIdentity(BaseModel):
    nombre: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    email: EmailStr = Field(max_length=254)

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("nombre")
    @classmethod
    def reject_null(cls, value: str) -> str:
        if "\x00" in value:
            raise ValueError("Nombre no válido")
        return value


class _AccountExistsError(Exception):
    pass


def _insert_admin(session: Session, identity: _AdminIdentity, password_hash: str) -> int:
    try:
        if session.scalar(select(Usuario.id).where(Usuario.email == identity.email)) is not None:
            raise _AccountExistsError
        user = Usuario(
            nombre=identity.nombre, email=str(identity.email), password_hash=password_hash,
            rol="admin", activo=True, cliente_id=None,
        )
        session.add(user)
        session.commit()
        return user.id
    except Exception:
        session.rollback()
        raise


def main() -> int:
    password = confirmation = None
    try:
        if not sys.stdin.isatty():
            print("Abre una terminal interactiva para introducir la contraseña de forma oculta.")
            return 1
        settings = Settings()
        print(f"Base de destino: {settings.DB_NAME}")
        identity = _AdminIdentity(nombre=input("Nombre: "), email=input("Correo: "))
        with warnings.catch_warnings():
            # Impedir que getpass recurra a una entrada visible si falla la terminal.
            warnings.simplefilter("error", GetPassWarning)
            password = getpass("Contraseña (15–128 caracteres): ")
            confirmation = getpass("Repetir contraseña: ")
        if password != confirmation:
            print("Las contraseñas no coinciden. No se ha creado ninguna cuenta.")
            return 1
        password_hash = hash_password(password)
        password = confirmation = None
        with get_session_factory()() as session:
            user_id = _insert_admin(session, identity, password_hash)
        print(f"Administrador creado correctamente. ID: {user_id}")
        return 0
    except _AccountExistsError:
        print("El correo ya tiene una cuenta. No se han cambiado sus datos ni permisos.")
    except IntegrityError as error:
        if getattr(error.orig, "sqlstate", None) == "23505":
            print("El correo ya tiene una cuenta. No se han cambiado sus datos ni permisos.")
        else:
            print("No se pudo guardar la cuenta. No se han confirmado cambios.")
    except ValidationError:
        print("Configuración, nombre o correo no válidos. Revisa los campos sin compartir contraseñas.")
    except ValueError:
        print("La contraseña debe tener entre 15 y 128 caracteres, sin carácter nulo ni solo espacios.")
    except GetPassWarning:
        print("No se puede ocultar la contraseña en esta terminal. Operación cancelada.")
    except (EOFError, KeyboardInterrupt):
        print("Operación interrumpida. Comprueba si la cuenta llegó a guardarse antes de repetir.")
        return 130
    except HashingError:
        print("No se pudo proteger la contraseña. No se ha creado ninguna cuenta.")
    except SQLAlchemyError:
        print("No se pudo crear la cuenta. Revisa la conexión y que 004_usuarios.sql esté aplicado.")
    finally:
        password = confirmation = None
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
