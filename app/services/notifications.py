"""Outbox de correo: persistencia transaccional y entrega explícita sin reintentos."""
import logging
from datetime import datetime, timezone
from decimal import Decimal
from html import escape
from uuid import UUID, uuid4

import httpx2 as httpx
from sqlalchemy import select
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
    def __init__(self, code: str, uncertain: bool = False):
        self.code = code
        self.uncertain = uncertain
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
        raise DeliveryError("red_resultado_incierto", uncertain=True) from None
    if response.status_code >= 500 or response.status_code == 408:
        raise DeliveryError("proveedor_resultado_incierto", uncertain=True)
    if response.status_code == 429:
        raise DeliveryError("limite_proveedor")
    if not 200 <= response.status_code < 300:
        raise DeliveryError("rechazo_proveedor")
    try:
        provider_id = str(UUID(response.json()["id"]))
    except (ValueError, TypeError, KeyError, AttributeError):
        raise DeliveryError("respuesta_resultado_incierto", uncertain=True) from None
    return provider_id


def deliver_one(session: Session, settings: NotificationSettings, *, transport=None) -> bool:
    """Reclamar una vez; caída tras reclamar queda en enviando para revisión en #41."""
    if not settings.NOTIFICATIONS_ENABLED or not settings.RESEND_API_KEY.get_secret_value():
        raise DeliveryError("configuracion")
    notice = session.scalar(select(Notificacion).where(
        Notificacion.estado == "pendiente", Notificacion.intentos == 0,
    ).order_by(Notificacion.fecha_creacion, Notificacion.id).with_for_update(skip_locked=True).limit(1))
    if notice is None:
        session.rollback()
        return False
    notice.estado = "enviando"
    notice.intentos += 1
    notice.fecha_intento = datetime.now(timezone.utc)
    # Persistir la reclamación ANTES de salir a la red. Otro proceso no lo toma.
    session.commit()
    try:
        notice.proveedor_id = send_resend(notice.payload, notice.id, settings, transport=transport)
        notice.estado = "aceptada"
        notice.error_codigo = None
    except DeliveryError as error:
        notice.estado = "incierta" if error.uncertain else "fallida"
        notice.error_codigo = error.code
    session.commit()
    logger.info("Procesada notificación de pedido: %s", notice.estado)
    return True
