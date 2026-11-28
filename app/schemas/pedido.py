from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StrictInt, computed_field

from app.schemas.cliente import ClienteRead
from app.schemas.variante import VarianteRead


class LineaPedidoCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid", json_schema_extra={"examples": [{"variante_id": 1, "cantidad": 2}]}
    )

    variante_id: Annotated[StrictInt, Field(gt=0, le=9223372036854775807)]
    cantidad: Annotated[StrictInt, Field(gt=0, le=2147483647)]


class PedidoCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid", json_schema_extra={"examples": [{"cliente_id": 1, "lineas": [{"variante_id": 1, "cantidad": 2}]}]}
    )

    cliente_id: Annotated[StrictInt, Field(gt=0, le=9223372036854775807)]
    lineas: Annotated[list[LineaPedidoCreate], Field(min_length=1, max_length=1000)]


class DetallePedidoRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    pedido_id: int
    variante_id: int
    cantidad: int
    precio_unitario: Decimal

    @computed_field
    @property
    def subtotal(self) -> Decimal:
        return (self.precio_unitario * self.cantidad).quantize(Decimal("0.01"))


class PedidoRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    cliente_id: int
    fecha_creacion: datetime
    estado: str
    detalles: list[DetallePedidoRead]

    @computed_field
    @property
    def total(self) -> Decimal:
        return sum((line.subtotal for line in self.detalles), Decimal("0.00"))


class DetallePedidoConsulta(DetallePedidoRead):
    variante: VarianteRead


class PedidoConsulta(PedidoRead):
    cliente: ClienteRead
    detalles: list[DetallePedidoConsulta]


class PedidoPage(BaseModel):
    items: list[PedidoConsulta]
    total: int
    limit: int
    offset: int
