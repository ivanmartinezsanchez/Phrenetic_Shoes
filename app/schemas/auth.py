from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StrictInt, field_validator

from app.schemas.cliente import ClienteCreate


class RegistroCreate(ClienteCreate):
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "nombre": "Cliente de prueba", "email": "cuenta.nueva@example.com",
        "telefono": None, "password": "Una contraseña ficticia de ejemplo",
    }]})

    password: SecretStr

    @field_validator("password", mode="before")
    @classmethod
    def preserve_password(cls, value: object) -> object:
        # Evitar el recorte de espacios heredado de ClienteCreate.
        return SecretStr(value) if isinstance(value, str) else value

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: SecretStr) -> SecretStr:
        password = value.get_secret_value()

        if (
            not 15 <= len(password) <= 128
            or not password.strip()
            or "\x00" in password
        ):
            raise ValueError(
                "La contraseña debe tener entre 15 y 128 caracteres, "
                "sin carácter nulo ni solo espacios"
            )

        return value


class TokenRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    access_token: str = Field(min_length=1)
    token_type: Literal["bearer"] = "bearer"
    expires_in: StrictInt = Field(gt=0)
