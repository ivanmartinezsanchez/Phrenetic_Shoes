from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Boolean, CheckConstraint, Identity, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.modelos.pedido import Pedido
    from app.modelos.usuario import Usuario


class Cliente(Base):
    __tablename__ = "clientes"
    __table_args__ = (
        CheckConstraint("btrim(nombre) <> ''"),
        CheckConstraint("email = lower(btrim(email)) AND email <> ''"),
        CheckConstraint("telefono IS NULL OR btrim(telefono) <> ''"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    telefono: Mapped[str | None] = mapped_column(String(30))
    activo: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))

    pedidos: Mapped[list[Pedido]] = relationship(
        back_populates="cliente", passive_deletes="all"
    )

    usuario: Mapped[Usuario | None] = relationship(
        back_populates="cliente", uselist=False, passive_deletes="all"
    )
