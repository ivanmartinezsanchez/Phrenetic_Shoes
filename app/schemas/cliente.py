from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class ClienteCreate(BaseModel):
    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "nombre": "Ana Ejemplo",
                    "email": "ana.nueva@example.com",
                    "telefono": "+34 600 000 000",
                }
            ]
        },
    )

    nombre: str = Field(min_length=1, max_length=120)
    email: EmailStr = Field(
        max_length=254,
        description="Se guarda sin espacios exteriores y en minúsculas.",
    )
    telefono: str | None = Field(default=None, min_length=1, max_length=30)

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("nombre", "telefono")
    @classmethod
    def reject_null_character(cls, value: str | None) -> str | None:
        if value is not None and "\x00" in value:
            raise ValueError("El campo contiene un carácter no permitido")
        return value


class ClienteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nombre: str
    email: str
    telefono: str | None
    activo: bool


class ClientePage(BaseModel):
    items: list[ClienteRead]
    total: int
    limit: int
    offset: int
