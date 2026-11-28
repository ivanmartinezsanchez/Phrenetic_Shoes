from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.schemas.variante import VarianteRead


class ProductoCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "nombre": "CristianVarela",
                    "precio": "49.90",
                    "marca": "Phrenetic",
                    "descripcion": "Modelo de calzado.",
                }
            ]
        },
    )

    nombre: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)
    ]
    precio: Decimal = Field(
        gt=0,
        max_digits=10,
        decimal_places=2,
        allow_inf_nan=False,
        description="Precio final en EUR con IVA incluido, común a las variantes.",
    )
    marca: Annotated[
        str, StringConstraints(strip_whitespace=True, max_length=80)
    ] | None = None
    descripcion: str | None = None

    @field_validator("nombre", "marca", "descripcion")
    @classmethod
    def reject_null_character(cls, value: str | None) -> str | None:
        if value is not None and "\x00" in value:
            raise ValueError("El campo contiene un carácter no permitido")
        return value

    @field_validator("precio")
    @classmethod
    def normalize_price(cls, value: Decimal) -> Decimal:
        return value.quantize(Decimal("0.01"))


class ProductoRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nombre: str
    marca: str | None
    descripcion: str | None
    precio: Decimal
    activo: bool


class ProductoCatalogRead(ProductoRead):
    variantes: list[VarianteRead]


class ProductoPage(BaseModel):
    items: list[ProductoCatalogRead]
    total: int
    limit: int
    offset: int
