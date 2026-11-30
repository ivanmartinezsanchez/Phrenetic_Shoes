"""Envío Gmail por HTTPS para proveedores que bloquean SMTP."""
import base64
from email.policy import SMTP

import httpx2 as httpx

TOKEN_URL = 'https://oauth2.googleapis.com/token'
SEND_URL = 'https://gmail.googleapis.com/gmail/v1/users/me/messages/send'


def send_gmail_message(message, settings):
    credentials = {
        'client_id': settings.MFA_GMAIL_CLIENT_ID.get_secret_value(),
        'client_secret': settings.MFA_GMAIL_CLIENT_SECRET.get_secret_value(),
        'refresh_token': settings.MFA_GMAIL_REFRESH_TOKEN.get_secret_value(),
        'grant_type': 'refresh_token',
    }
    if not all(credentials.values()):
        raise RuntimeError('Gmail API no configurada')
    try:
        # Orígenes fijos, TLS verificado, sin proxies del entorno ni redirecciones.
        # Se renueva por envío; no se persisten access tokens ni códigos en disco.
        with httpx.Client(timeout=settings.MFA_SMTP_TIMEOUT_SECONDS,
                          follow_redirects=False, trust_env=False) as client:
            token_response = client.post(TOKEN_URL, data=credentials)
            if token_response.status_code != 200:
                raise ValueError('Renovación rechazada')
            payload = token_response.json()
            token = payload.get('access_token')
            if (not isinstance(token, str) or not token or len(token) > 8192
                    or any(char.isspace() for char in token)
                    or payload.get('token_type', '').lower() != 'bearer'):
                raise ValueError('Respuesta OAuth no válida')
            raw = base64.urlsafe_b64encode(message.as_bytes(policy=SMTP)).decode('ascii')
            response = client.post(SEND_URL, headers={'Authorization': 'Bearer ' + token}, json={'raw': raw})
            if response.status_code != 200:
                raise ValueError('Envío rechazado')
            result = response.json()
            if not isinstance(result.get('id'), str) or not result['id']:
                raise ValueError('Respuesta Gmail no válida')
    except Exception:
        # Nunca propagar cuerpo HTTP, credenciales, access token o MIME con el código.
        raise RuntimeError('No se ha podido enviar el código mediante Gmail API') from None
