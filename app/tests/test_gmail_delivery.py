import base64
from email import message_from_bytes
from urllib.parse import parse_qs
from unittest.mock import Mock

import httpx2 as httpx
import pytest
from pydantic import ValidationError

from app.config.settings import MFASettings, Settings
from app.services import gmail_delivery, mfa
from app.db.session import build_database_url


@pytest.fixture
def gmail(monkeypatch):
    settings=MFASettings(_env_file=None, MFA_EMAIL_TRANSPORT='gmail_api',
        MFA_SMTP_USER='sender.ficticio@gmail.com', MFA_SMTP_PASSWORD='',
        MFA_GMAIL_CLIENT_ID='cliente-ficticio.apps.googleusercontent.com',
        MFA_GMAIL_CLIENT_SECRET='secreto-cliente-ficticio',
        MFA_GMAIL_REFRESH_TOKEN='refresh-ficticio')
    monkeypatch.setattr(mfa,'MFASettings',lambda:settings)
    return settings


def transport(monkeypatch, handler):
    client_class=httpx.Client
    observed=[]
    def factory(**kwargs):
        observed.append(kwargs)
        return client_class(transport=httpx.MockTransport(handler),**kwargs)
    monkeypatch.setattr(gmail_delivery.httpx,'Client',factory)
    return observed


def test_gmail_api_renews_and_sends_only_over_https(monkeypatch,gmail,caplog):
    requests=[]
    def handler(request):
        requests.append(request)
        if str(request.url)==gmail_delivery.TOKEN_URL:
            form=parse_qs(request.content.decode())
            assert form['grant_type']==['refresh_token']
            assert form['refresh_token']==['refresh-ficticio']
            assert 'Authorization' not in request.headers
            return httpx.Response(200,json={'access_token':'access-ficticio','token_type':'Bearer'})
        assert str(request.url)==gmail_delivery.SEND_URL
        assert request.headers['Authorization']=='Bearer access-ficticio'
        import json
        body=json.loads(request.content)
        message=message_from_bytes(base64.urlsafe_b64decode(body['raw']))
        assert message['To']=='recipient@example.com'
        assert 'sender.ficticio@gmail.com' in message['From']
        assert '123456' in message.get_payload(decode=True).decode('utf-8')
        assert b'refresh-ficticio' not in request.content
        return httpx.Response(200,json={'id':'mensaje-ficticio'})
    options=transport(monkeypatch,handler)
    monkeypatch.setattr(mfa.smtplib,'SMTP_SSL',lambda *a,**kw:pytest.fail('No recurrir a SMTP'))
    mfa.send_code('recipient@example.com','123456')
    assert len(requests)==2
    assert options[0]['trust_env'] is False and options[0]['follow_redirects'] is False
    assert options[0]['timeout']==5
    assert all(value not in caplog.text for value in ('refresh-ficticio','secreto-cliente-ficticio','access-ficticio','123456'))


@pytest.mark.parametrize('status',[400,401,403,429,500,302])
def test_failed_refresh_never_sends_or_exposes_google_error(monkeypatch,gmail,status):
    requests=[]
    def handler(request):
        requests.append(request)
        return httpx.Response(status,json={'error':'refresh-ficticio secreto-cliente-ficticio'})
    transport(monkeypatch,handler)
    with pytest.raises(RuntimeError) as error:mfa.send_code('recipient@example.com','123456')
    assert len(requests)==1
    assert str(error.value)=='No se ha podido enviar el código mediante Gmail API'


@pytest.mark.parametrize('payload',[{}, {'access_token':'token'}, {'access_token':'bad\ntoken','token_type':'Bearer'}, {'access_token':123,'token_type':'Bearer'}, []])
def test_malformed_token_response_fails_closed(monkeypatch,gmail,payload):
    transport(monkeypatch,lambda request:httpx.Response(200,json=payload))
    with pytest.raises(RuntimeError):mfa.send_code('recipient@example.com','123456')


@pytest.mark.parametrize('status',[401,403,429,500,302])
def test_failed_send_is_not_retried_or_sent_via_smtp(monkeypatch,gmail,status):
    requests=[]
    def handler(request):
        requests.append(request)
        return httpx.Response(200,json={'access_token':'access-ficticio','token_type':'Bearer'}) if len(requests)==1 else httpx.Response(status,json={'error':'access-ficticio 123456'})
    transport(monkeypatch,handler)
    with pytest.raises(RuntimeError) as error:mfa.send_code('recipient@example.com','123456')
    assert len(requests)==2 and '123456' not in str(error.value) and 'access-ficticio' not in str(error.value)


def test_network_timeout_is_generic(monkeypatch,gmail):
    def handler(request):raise httpx.ReadTimeout('refresh-ficticio',request=request)
    transport(monkeypatch,handler)
    with pytest.raises(RuntimeError) as error:mfa.send_code('recipient@example.com','123456')
    assert 'refresh-ficticio' not in str(error.value)


def test_missing_oauth_configuration_does_not_contact_google(monkeypatch,gmail):
    from pydantic import SecretStr
    gmail.MFA_GMAIL_REFRESH_TOKEN=SecretStr('')
    monkeypatch.setattr(gmail_delivery.httpx,'Client',lambda **kw:pytest.fail('No contactar sin configuración'))
    with pytest.raises(RuntimeError,match='no configurada'):mfa.send_code('recipient@example.com','123456')


@pytest.mark.parametrize('field',['MFA_GMAIL_CLIENT_ID','MFA_GMAIL_CLIENT_SECRET','MFA_GMAIL_REFRESH_TOKEN'])
def test_oauth_controls_are_rejected_without_printing_secret(field):
    with pytest.raises(ValidationError) as error:MFASettings(_env_file=None,**{field:'secreto\nprivado'})
    assert 'secreto' not in str(error.value)


@pytest.mark.parametrize('mode',['prefer','require','verify-full'])
def test_postgresql_tls_options_reach_sqlalchemy_url(mode):
    settings=Settings(_env_file=None,DB_HOST='db.example.com',DB_PORT=5432,DB_NAME='phrenetic_cloud',DB_USER='app',DB_PASSWORD='ficticia',DB_SSLMODE=mode,DB_SSLROOTCERT='system')
    url=build_database_url(settings,settings.DB_NAME)
    assert url.query=={'sslmode':mode,'sslrootcert':'system'}
    assert 'ficticia' not in str(url)
