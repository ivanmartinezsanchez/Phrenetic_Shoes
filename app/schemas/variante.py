from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator


class VarianteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    producto_id: int
    sku: str
    talla: str
    color: str
    stock: int
    activo: bool


class VarianteCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid", json_schema_extra={"examples": [{"producto_id": 1, "talla": "38", "color": "rojo", "stock": 5}]}
    )

    producto_id: Annotated[StrictInt, Field(gt=0, le=9223372036854775807)]
    talla: Literal["36", "37", "38", "39", "40"]
    color: Literal["verde", "amarillo", "rojo"]
    stock: Annotated[StrictInt, Field(ge=0, le=2147483647)] = 0


class ReposicionCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid", json_schema_extra={"examples": [{"cantidad": 3}]}
    )

    cantidad: Annotated[StrictInt, Field(gt=0, le=2147483647)]


class AjusteStockCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid", json_schema_extra={"examples": [{"cantidad": -2}]}
    )

    cantidad: Annotated[StrictInt, Field(ge=-2147483647, le=2147483647)]

    @field_validator("cantidad")
    @classmethod
    def reject_zero(cls, value: int) -> int:
        if value == 0:
            raise ValueError("El ajuste debe sumar o restar unidades")
        return value
