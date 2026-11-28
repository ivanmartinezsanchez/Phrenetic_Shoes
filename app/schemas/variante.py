from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt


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
    model_config = ConfigDict(extra="forbid")

    producto_id: Annotated[StrictInt, Field(gt=0, le=9223372036854775807)]
    talla: Literal["36", "37", "38", "39", "40"]
    color: Literal["verde", "amarillo", "rojo"]
    stock: Annotated[StrictInt, Field(ge=0, le=2147483647)] = 0
