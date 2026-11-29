from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, String, text, CheckConstraint, UniqueConstraint, Index
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Notificacion(Base):
    """Aviso persistido junto al pedido; nunca se devuelve en la API comercial."""

    __tablename__ = "notificaciones"
    __table_args__ = (
        CheckConstraint("tipo IN ('pedido.registrado','pedido.cancelado')"),
        CheckConstraint("jsonb_typeof(payload) = 'object'"),
        CheckConstraint("estado IN ('pendiente','enviando','aceptada','fallida','incierta')"),
        CheckConstraint("intentos >= 0"),
        CheckConstraint("id ~ '^[0-9a-f]{32}$'", name="notificaciones_id_check"),
        UniqueConstraint("pedido_id", "tipo", name="notificaciones_pedido_tipo_key"),
        Index("ix_notificaciones_pendientes", "fecha_creacion", "id", postgresql_where=text("estado='pendiente'")),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    pedido_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("pedidos.id", ondelete="RESTRICT"))
    tipo: Mapped[str] = mapped_column(String(24))
    payload: Mapped[dict] = mapped_column(JSONB)
    estado: Mapped[str] = mapped_column(String(12), default="pendiente", server_default=text("'pendiente'"))
    intentos: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    fecha_creacion: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP"))
    fecha_intento: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    proveedor_id: Mapped[str | None] = mapped_column(String(36))
    error_codigo: Mapped[str | None] = mapped_column(String(32))
