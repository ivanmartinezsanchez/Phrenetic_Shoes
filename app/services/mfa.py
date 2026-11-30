"""Códigos de administrador: hash HMAC, un uso, cinco minutos y cinco intentos."""
import hashlib
import hmac
import secrets
import smtplib
import ssl
from datetime import datetime,timedelta,timezone
from email.message import EmailMessage
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select,update
from sqlalchemy.orm import Session
from app.config.settings import MFASettings
from app.modelos import Usuario
from app.modelos.desafio_mfa import DesafioMFA
from app.schemas.auth import MFAChallengeRead


def account_available(user,now=None):
    current=now or datetime.now(timezone.utc)
    return user is not None and user.activo and (user.fecha_expiracion is None or current < user.fecha_expiracion)


def digest(code,challenge_id,jwt_settings):
    return hmac.new(jwt_settings.JWT_SECRET_KEY.get_secret_value().encode(),
                    ('admin-mfa:'+challenge_id+':'+code).encode(),hashlib.sha256).hexdigest()


def send_code(recipient,code):
    settings=MFASettings()
    if not settings.MFA_SMTP_USER:
        raise RuntimeError('Correo MFA no configurado')
    message=EmailMessage()
    message['From']='PhreneticShoes <'+settings.MFA_SMTP_USER+'>'
    message['To']=recipient
    message['Subject']='PhreneticShoes · Código de acceso de administrador'
    message.set_content('Tu código de acceso es: '+code+'\nCaduca en 5 minutos y solo se puede usar una vez.\nSi no has solicitado entrar, ignora este mensaje.')
    if settings.MFA_EMAIL_TRANSPORT == "gmail_api":
        from app.services.gmail_delivery import send_gmail_message
        send_gmail_message(message, settings)
        return
    if not settings.MFA_SMTP_PASSWORD.get_secret_value():
        raise RuntimeError('Correo MFA no configurado')
    # Gmail requiere credencial de aplicación/OAuth, nunca la contraseña normal.
    with smtplib.SMTP_SSL('smtp.gmail.com',465,context=ssl.create_default_context(),timeout=settings.MFA_SMTP_TIMEOUT_SECONDS) as smtp:
        smtp.login(settings.MFA_SMTP_USER,settings.MFA_SMTP_PASSWORD.get_secret_value().replace(' ',''))
        smtp.send_message(message)


def start_challenge(session:Session,user,jwt_settings):
    now=datetime.now(timezone.utc)
    latest=session.scalar(select(DesafioMFA).where(DesafioMFA.usuario_id==user.id).order_by(DesafioMFA.creado.desc()).limit(1))
    if latest is not None and (now-latest.creado).total_seconds()<60:
        raise HTTPException(429,'Espera un minuto antes de pedir otro código',headers={'Retry-After':'60'})
    session.execute(update(DesafioMFA).where(DesafioMFA.usuario_id==user.id,DesafioMFA.usado.is_(False)).values(usado=True))
    code=f'{secrets.randbelow(1000000):06d}'
    key=uuid4().hex
    challenge=DesafioMFA(id=key,usuario_id=user.id,codigo_hash=digest(code,key,jwt_settings),vence=now+timedelta(minutes=5))
    session.add(challenge);session.commit()
    try:send_code(user.email,code)
    except Exception:
        challenge.usado=True;session.commit()
        raise HTTPException(503,'No se ha podido enviar el código. Inténtalo más tarde') from None
    return MFAChallengeRead(challenge_id=key,expires_in=300)


def verify_challenge(session:Session,key,code,jwt_settings):
    identity=session.scalar(select(DesafioMFA.usuario_id).where(DesafioMFA.id==key))
    if identity is None:raise HTTPException(401,'Código no válido o caducado')
    # Orden de bloqueos constante con el inicio: primero usuario, después desafío.
    user=session.scalar(select(Usuario).where(Usuario.id==identity).with_for_update().execution_options(populate_existing=True))
    challenge=session.scalar(select(DesafioMFA).where(DesafioMFA.id==key).with_for_update().execution_options(populate_existing=True))
    now=datetime.now(timezone.utc)
    if not account_available(user,now) or user.rol!='admin' or challenge.usado or now>=challenge.vence or challenge.intentos>=5:
        session.rollback();raise HTTPException(401,'Código no válido o caducado')
    challenge.intentos+=1
    valid=hmac.compare_digest(challenge.codigo_hash,digest(code,key,jwt_settings))
    if valid or challenge.intentos>=5:challenge.usado=True
    session.commit()
    if not valid:raise HTTPException(401,'Código no válido o caducado')
    return user
