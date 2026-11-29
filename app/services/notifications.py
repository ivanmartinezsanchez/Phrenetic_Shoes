"""Outbox de correo: persistencia transaccional y entrega con reservas, reintentos limitados y recuperación."""
import logging
from datetime import datetime, timedelta
from decimal import Decimal
from html import escape
from uuid import UUID, uuid4

import httpx2 as httpx
from sqlalchemy import select, func, or_
from sqlalchemy.orm import Session

from app.config.settings import NotificationSettings
from app.modelos.notificacion import Notificacion

logger = logging.getLogger("phrenetic")
FROM = "PhreneticShoes <onboarding@resend.dev>"


def enqueue_order_notification(session: Session, order, kind: str) -> None:
    """No hace commit ni accede a la red: el pedido y su aviso se confirman juntos."""
    settings = NotificationSettings()
    if not settings.NOTIFICATIONS_ENABLED:
        return
    if kind not in {"pedido.registrado", "pedido.cancelado"}:
        raise ValueError("Tipo de notificación no admitido")
    session.flush()  # Obtener ID y detalles antes de congelar el mensaje.
    total = sum((line.cantidad * line.precio_unitario for line in order.detalles), Decimal("0.00"))
    label = "registrado" if kind == "pedido.registrado" else "cancelado"
    subject = f"[PRUEBA] PhreneticShoes · Pedido #{order.id} {label}"
    body = (f"PRUEBA de PhreneticShoes. Tu pedido #{order.id} se ha {label}. "
            f"Importe histórico: {total:.2f} EUR. Este mensaje procede de un entorno de pruebas.")
    payload = {"from": FROM, "to": [settings.NOTIFICATIONS_TEST_TO],
               "subject": subject, "text": body,
               "html": '<div style="font-family:Arial,sans-serif;background:#111b17;color:#f2f7ed;padding:28px">'
                       '<h1 style="color:#b0f06c">PhreneticShoes</h1><p>' + escape(body) + '</p></div>'}
    session.add(Notificacion(id=uuid4().hex, pedido_id=order.id, tipo=kind, payload=payload))


class DeliveryError(Exception):
    """Solo un código fijo; nunca incluir respuesta, token ni destinatarios."""
    def __init__(self, code: str, uncertain: bool = False, retryable: bool = False, retry_after: int = 0):
        self.code = code
        self.uncertain = uncertain
        self.retryable = retryable
        self.retry_after = retry_after
        super().__init__(code)


def send_resend(payload: dict, key: str, settings: NotificationSettings, *, transport=None) -> str:
    if not settings.NOTIFICATIONS_ENABLED or not settings.RESEND_API_KEY.get_secret_value():
        raise DeliveryError("configuracion")
    # El destino está congelado en el aviso; si cambia la configuración, no
    # redirigir mensajes antiguos ni enviar a un destinatario no autorizado.
    if payload.get("to") != [settings.NOTIFICATIONS_TEST_TO] or payload.get("from") != FROM:
        raise DeliveryError("destino_no_autorizado")
    try:
        with httpx.Client(timeout=settings.NOTIFICATIONS_TIMEOUT_SECONDS,
                          follow_redirects=False, trust_env=False, transport=transport) as client:
            response = client.post("https://api.resend.com/emails", json=payload, headers={
                "Authorization": "Bearer " + settings.RESEND_API_KEY.get_secret_value(),
                "Idempotency-Key": "phrenetic/" + key,
            })
    except httpx.HTTPError:
        raise DeliveryError("red_resultado_incierto", uncertain=True, retryable=True) from None
    try:
        error_name = response.json().get("name") if response.status_code >= 400 else None
    except (ValueError, AttributeError):
        error_name = None
    if not isinstance(error_name, str):
        error_name = None
    header = response.headers.get("retry-after", "")
    retry_after = min(86400, int(header)) if header.isascii() and header.isdecimal() and len(header) <= 10 else 0
    if response.status_code == 409 and error_name == "concurrent_idempotent_requests":
        raise DeliveryError("peticion_concurrente", uncertain=True, retryable=True, retry_after=retry_after)
    if response.status_code >= 500 or response.status_code == 408:
        raise DeliveryError("proveedor_resultado_incierto", uncertain=True, retryable=True, retry_after=retry_after)
    if response.status_code == 429:
        if error_name in {"daily_quota_exceeded", "monthly_quota_exceeded"}:
            raise DeliveryError("cuota_proveedor")
        raise DeliveryError("limite_proveedor", retryable=True, retry_after=retry_after)
    if not 200 <= response.status_code < 300:
        raise DeliveryError("rechazo_proveedor")
    try:
        provider_id = str(UUID(response.json()["id"]))
    except (ValueError, TypeError, KeyError, AttributeError):
        raise DeliveryError("respuesta_resultado_incierto", uncertain=True, retryable=True) from None
    return provider_id



RETRY_WINDOW = timedelta(hours=23)


def _clock(session: Session, now: datetime | None) -> datetime:
    """Reloj de PostgreSQL en producción; inyección explícita para pruebas sin esperar."""
    if now is not None:
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("Se requiere fecha con zona horaria")
        return now
    return session.scalar(select(func.clock_timestamp()))


def _stop_reason(notice: Notificacion, settings: NotificationSettings, now: datetime) -> str | None:
    if notice.intentos >= settings.NOTIFICATIONS_MAX_ATTEMPTS:
        return "agotada"
    if notice.intentos > 0 and (notice.fecha_limite is None or now >= notice.fecha_limite):
        return "revision"
    return None


def _release(notice: Notificacion) -> None:
    notice.reserva_token = None
    notice.reserva_hasta = None


def recover_expired(session: Session, settings: NotificationSettings, *, now=None) -> int:
    """Liberar reservas vencidas; nunca tocar reservas vigentes de otros procesos."""
    current = _clock(session, now)
    notices = session.scalars(select(Notificacion).where(
        Notificacion.estado == "enviando",
        or_(Notificacion.reserva_hasta <= current, Notificacion.reserva_hasta.is_(None)),
    ).order_by(Notificacion.reserva_hasta, Notificacion.id)
      .with_for_update(skip_locked=True).limit(20).execution_options(populate_existing=True)).all()
    for notice in notices:
        notice.resultado_incierto = True
        notice.estado = _stop_reason(notice, settings, current) or "reintento"
        notice.error_codigo = "reserva_vencida"
        notice.proximo_intento = current
        _release(notice)
    session.commit()
    return len(notices)


def _claim(session: Session, settings: NotificationSettings, *, now=None):
    current = _clock(session, now)
    # Acotar el barrido de filas terminales para no monopolizar el proceso.
    for _ in range(20):
        notice = session.scalar(select(Notificacion).where(
            Notificacion.estado.in_(("pendiente", "reintento")),
            Notificacion.proximo_intento <= current,
        ).order_by(Notificacion.proximo_intento, Notificacion.id)
          .with_for_update(skip_locked=True).limit(1).execution_options(populate_existing=True))
        if notice is None:
            session.commit()
            return None
        stop = _stop_reason(notice, settings, current)
        if stop:
            notice.estado = stop
            notice.error_codigo = "intentos_agotados" if stop == "agotada" else "ventana_vencida"
            _release(notice)
            session.flush()
            continue
        if notice.fecha_primer_intento is None:
            notice.fecha_primer_intento = current
            notice.fecha_limite = current + RETRY_WINDOW
        # Mantener un margen para la duración de la reserva y la petición.
        if current + timedelta(seconds=settings.NOTIFICATIONS_LEASE_SECONDS) >= notice.fecha_limite:
            notice.estado = "revision"
            notice.error_codigo = "ventana_insuficiente"
            session.flush()
            continue
        notice.estado = "enviando"
        notice.intentos += 1
        notice.fecha_intento = current
        notice.reserva_token = uuid4().hex
        notice.reserva_hasta = current + timedelta(seconds=settings.NOTIFICATIONS_LEASE_SECONDS)
        claim = (notice.id, notice.reserva_token, dict(notice.payload))
        session.commit()
        return claim
    session.commit()
    return None


def _retry_delay(notice: Notificacion, settings: NotificationSettings, retry_after: int) -> int:
    base = settings.NOTIFICATIONS_RETRY_BASE_SECONDS
    delay = min(3600, base * (2 ** min(notice.intentos - 1, 10)))
    jitter = int(notice.id[:8], 16) % (max(1, base // 4) + 1)
    return max(delay + jitter, retry_after)


def _finish(session: Session, claim, settings: NotificationSettings, *, provider_id=None, error=None, now=None):
    key, token, _ = claim
    current = _clock(session, now)
    # Un resultado de un proceso antiguo no sobrescribe al nuevo propietario.
    notice = session.scalar(select(Notificacion).where(
        Notificacion.id == key, Notificacion.estado == "enviando", Notificacion.reserva_token == token,
    ).with_for_update().execution_options(populate_existing=True))
    if notice is None:
        session.rollback()
        return
    if error is None:
        notice.estado = "aceptada"
        notice.proveedor_id = provider_id
        notice.error_codigo = None
        notice.resultado_incierto = False
    else:
        notice.resultado_incierto = notice.resultado_incierto or error.uncertain
        notice.error_codigo = error.code
        if not error.retryable:
            notice.estado = "revision" if notice.resultado_incierto else "fallida"
        else:
            notice.estado = _stop_reason(notice, settings, current) or "reintento"
            if notice.estado == "reintento":
                due = current + timedelta(seconds=_retry_delay(notice, settings, error.retry_after))
                if due + timedelta(seconds=settings.NOTIFICATIONS_LEASE_SECONDS) >= notice.fecha_limite:
                    notice.estado = "revision"
                else:
                    notice.proximo_intento = due
    _release(notice)
    session.commit()
    logger.info("Procesada notificación de pedido: %s", notice.estado)



def _claim_current(session: Session, claim, settings: NotificationSettings, *, now=None) -> bool:
    current = _clock(session, now)
    notice = session.scalar(select(Notificacion).where(
        Notificacion.id == claim[0], Notificacion.estado == "enviando",
        Notificacion.reserva_token == claim[1], Notificacion.reserva_hasta > current,
        Notificacion.fecha_limite > current + timedelta(seconds=settings.NOTIFICATIONS_LEASE_SECONDS),
    ).execution_options(populate_existing=True))
    session.commit()
    return notice is not None


def deliver_one(session: Session, settings: NotificationSettings, *, transport=None, now=None) -> bool:
    """Procesar un aviso vencido; recuperación y calendario persisten entre ejecuciones."""
    if not settings.NOTIFICATIONS_ENABLED or not settings.RESEND_API_KEY.get_secret_value():
        raise DeliveryError("configuracion")
    recover_expired(session, settings, now=now)
    claim = _claim(session, settings, now=now)
    if claim is None:
        return False
    key, _, payload = claim
    if not _claim_current(session, claim, settings, now=now):
        recover_expired(session, settings, now=now)
        return True
    try:
        provider_id = send_resend(payload, key, settings, transport=transport)
    except DeliveryError as error:
        _finish(session, claim, settings, error=error, now=now)
    else:
        _finish(session, claim, settings, provider_id=provider_id, now=now)
    return True
