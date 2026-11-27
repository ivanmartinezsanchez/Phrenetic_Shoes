from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.modelos.pedido import Pedido
    from app.modelos.variante import Variante


class DetallePedido(Base):
    __tablename__ = "detalles_pedido"
    __table_args__ = (
        CheckConstraint("cantidad > 0"),
        CheckConstraint("precio_unitario > 0 AND precio_unitario <> 'NaN'::numeric"),
        UniqueConstraint("pedido_id", "variante_id", name="uq_detalle_variante"),
        Index("ix_detalles_variante", "variante_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    pedido_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("pedidos.id", ondelete="RESTRICT")
    )
    variante_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("variantes.id", ondelete="RESTRICT")
    )
    cantidad: Mapped[int] = mapped_column(Integer)
    precio_unitario: Mapped[Decimal] = mapped_column(Numeric(10, 2))

    pedido: Mapped[Pedido] = relationship(back_populates="detalles")
    variante: Mapped[Variante] = relationship(back_populates="detalles")
