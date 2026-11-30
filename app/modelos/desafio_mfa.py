from datetime import datetime
from sqlalchemy import String, BigInteger, ForeignKey, DateTime, Integer, Boolean, text
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base


class DesafioMFA(Base):
    __tablename__ = 'desafios_mfa'
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    usuario_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('usuarios.id', ondelete='RESTRICT'))
    codigo_hash: Mapped[str] = mapped_column(String(64))
    vence: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    intentos: Mapped[int] = mapped_column(Integer, default=0, server_default=text('0'))
    usado: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text('FALSE'))
    creado: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text('CURRENT_TIMESTAMP'))
