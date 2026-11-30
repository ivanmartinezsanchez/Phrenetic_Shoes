from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StrictInt, field_validator

from app.schemas.cliente import ClienteCreate


class RegistroCreate(ClienteCreate):
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "nombre": "Cliente de prueba", "email": "cuenta.nueva@example.com",
        "telefono": None, "password": "Una contraseña ficticia de ejemplo",
    }]})

    rol: Literal["admin", "operador", "cliente"] = "cliente"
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


class MFAChallengeRead(BaseModel):
    mfa_required: Literal[True] = True
    challenge_id: str
    expires_in: int


class MFAVerify(BaseModel):
    model_config = ConfigDict(extra="forbid",hide_input_in_errors=True)
    challenge_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    codigo: SecretStr

    @field_validator('codigo')
    @classmethod
    def code_format(cls,value):
        import re
        if not re.fullmatch(r'[0-9]{6}',value.get_secret_value()):raise ValueError('Introduce los seis dígitos')
        return value
