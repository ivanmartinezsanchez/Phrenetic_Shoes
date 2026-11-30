from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.modelos.cliente import Cliente


class Usuario(Base):
    __tablename__ = "usuarios"
    __table_args__ = (
        CheckConstraint("btrim(nombre) <> ''", name="usuarios_nombre_check"),
        CheckConstraint(
            "email = lower(btrim(email)) AND email <> ''",
            name="usuarios_email_check",
        ),
        UniqueConstraint("email", name="usuarios_email_key"),
        CheckConstraint(
            "btrim(password_hash) <> ''", name="usuarios_password_hash_check"
        ),
        CheckConstraint(
            "rol IN ('admin', 'operador', 'cliente')", name="usuarios_rol_check"
        ),
        UniqueConstraint("cliente_id", name="usuarios_cliente_id_key"),
        CheckConstraint(
            "(rol = 'cliente' AND cliente_id IS NOT NULL) "
            "OR (rol IN ('admin', 'operador') AND cliente_id IS NULL)",
            name="usuarios_rol_cliente_check",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254))
    password_hash: Mapped[str] = mapped_column(Text)
    rol: Mapped[str] = mapped_column(String(20))
    activo: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    fecha_creacion: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP")
    )
    cliente_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey(
            "clientes.id", ondelete="RESTRICT", name="usuarios_cliente_id_fkey"
        ),
    )

    cliente: Mapped[Cliente | None] = relationship(back_populates="usuario")

    fecha_expiracion: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
