from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    String,
    desc,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.modelos.cliente import Cliente
    from app.modelos.detalle_pedido import DetallePedido


class Pedido(Base):
    __tablename__ = "pedidos"
    __table_args__ = (
        CheckConstraint("estado IN ('pendiente','completado','cancelado')"),
        Index("ix_pedidos_cliente", "cliente_id"),
        Index("ix_pedidos_fecha", desc("fecha_creacion"), desc("id")),
        Index("ix_pedidos_estado_fecha", "estado", desc("fecha_creacion"), desc("id")),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    cliente_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("clientes.id", ondelete="RESTRICT")
    )
    fecha_creacion: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP")
    )
    estado: Mapped[str] = mapped_column(String(20), server_default=text("'pendiente'"))

    cliente: Mapped[Cliente] = relationship(back_populates="pedidos")
    detalles: Mapped[list[DetallePedido]] = relationship(
        back_populates="pedido", passive_deletes="all", order_by="DetallePedido.variante_id"
    )
