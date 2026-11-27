from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    FetchedValue,
    ForeignKey,
    Identity,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.modelos.detalle_pedido import DetallePedido
    from app.modelos.producto import Producto


class Variante(Base):
    __tablename__ = "variantes"
    __table_args__ = (
        CheckConstraint("talla IN ('36','37','38','39','40')"),
        CheckConstraint("color IN ('verde','amarillo','rojo')"),
        CheckConstraint("stock >= 0"),
        UniqueConstraint("producto_id", "talla", "color", name="uq_variante"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    producto_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("productos.id", ondelete="RESTRICT")
    )
    sku: Mapped[str] = mapped_column(String(64), unique=True, server_default=FetchedValue())
    talla: Mapped[str] = mapped_column(String(10))
    color: Mapped[str] = mapped_column(String(50))
    stock: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    activo: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))

    producto: Mapped[Producto] = relationship(back_populates="variantes")
    detalles: Mapped[list[DetallePedido]] = relationship(
        back_populates="variante", passive_deletes="all"
    )
