import pytest
from pydantic import ValidationError

from app.schemas.auth import RegistroCreate, TokenRead


def registration_data(**changes):
    return {
        "nombre": "  Prueba  ",
        "email": "  PRUEBA@EXAMPLE.COM  ",
        "password": "Una contraseña ficticia para tests",
        **changes,
    }


@pytest.mark.parametrize("password", [
    "  Una frase ficticia con espacios  ",
    " " + "a" * 13 + " ",
    "a" * 128,
    "Frase con tildes áéíóú y espacios",
])
def test_registration_preserves_password_and_normalizes_identity(password):
    user = RegistroCreate(**registration_data(password=password))
    assert user.password.get_secret_value() == password
    assert user.nombre == "Prueba"
    assert str(user.email) == "prueba@example.com"
    assert user.telefono is None
    assert password not in repr(user)
    assert password not in user.model_dump_json()


@pytest.mark.parametrize("changes", [
    {"password": "corta"},
    {"password": "x" * 129},
    {"password": " " * 15},
    {"password": "a" * 15 + "\x00"},
    {"password": None},
    {"password": 123},
    {"rol": "desconocido"},
    {"cliente_id": 1},
    {"email": "incorrecto"},
])
def test_registration_rejects_invalid_fields(changes):
    with pytest.raises(ValidationError):
        RegistroCreate(**registration_data(**changes))


@pytest.mark.parametrize("duration", [1, 1800])
def test_token_response_accepts_positive_integer_duration(duration):
    token = TokenRead(access_token="token_ficticio", expires_in=duration)
    assert token.model_dump() == {
        "access_token": "token_ficticio",
        "token_type": "bearer",
        "expires_in": duration,
    }


@pytest.mark.parametrize("changes", [
    {"access_token": ""},
    {"expires_in": -1},
    {"expires_in": 0},
    {"expires_in": True},
    {"expires_in": 1.5},
    {"expires_in": "1800"},
    {"token_type": "otro"},
    {"campo_adicional": 1},
])
def test_token_response_rejects_invalid_fields(changes):
    with pytest.raises(ValidationError):
        TokenRead(**{
            "access_token": "token_ficticio",
            "expires_in": 1800,
            **changes,
        })
