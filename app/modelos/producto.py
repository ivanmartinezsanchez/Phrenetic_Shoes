from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Identity,
    Numeric,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.modelos.variante import Variante


class Producto(Base):
    __tablename__ = "productos"
    __table_args__ = (
        CheckConstraint("btrim(nombre) <> ''"),
        CheckConstraint("precio > 0 AND precio <> 'NaN'::numeric"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    nombre: Mapped[str] = mapped_column(String(150))
    marca: Mapped[str | None] = mapped_column(String(80))
    descripcion: Mapped[str | None] = mapped_column(Text)
    precio: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    activo: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))

    variantes: Mapped[list[Variante]] = relationship(
        back_populates="producto", passive_deletes="all", order_by="Variante.id"
    )
