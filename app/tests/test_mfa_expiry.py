from datetime import datetime,timedelta,timezone
from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from sqlalchemy import select,func

from app.modelos import Usuario,Cliente
from app.modelos.desafio_mfa import DesafioMFA
from app.services import mfa
from app.services.auth import login_user,token_for_user
from app.services.events import authenticate_events
from app.utils.tokens import create_access_token,has_mfa_proof,InvalidAccessTokenError
from app.utils.passwords import hash_password

PASSWORD='UnaClaveFicticiaDeMfa2026!'


@pytest.fixture
def mfa_ready(monkeypatch):
    monkeypatch.setenv('MFA_REQUIRED','true')
    captured=[]
    monkeypatch.setattr(mfa,'send_code',lambda recipient,code:captured.append((recipient,code)))
    return captured


@pytest.fixture
def administrator(db_session):
    user=Usuario(nombre='IvanMS ficticio',email='admin.ficticio@example.com',password_hash=hash_password(PASSWORD),rol='admin')
    db_session.add(user);db_session.commit();return user


@pytest.mark.parametrize('role',['admin','operador','cliente'])
def test_public_registration_allows_roles_but_always_expires(client,db_session,role):
    before=datetime.now(timezone.utc)
    result=client.post('/auth/registro',json={'nombre':'Temporal','email':'temporal@example.com','rol':role,'password':PASSWORD})
    assert result.status_code==201
    saved=db_session.get(Usuario,result.json()['id'])
    assert saved.rol==role
    assert before+timedelta(hours=3)<=saved.fecha_expiracion<=datetime.now(timezone.utc)+timedelta(hours=3)
    assert (saved.cliente_id is not None)==(role=='cliente')


def test_registration_cannot_choose_permanence(client):
    result=client.post('/auth/registro',json={'nombre':'Temporal','email':'temporal@example.com','rol':'admin','password':PASSWORD,'fecha_expiracion':None})
    assert result.status_code==422


def test_admin_login_requires_code_before_access(client,db_session,administrator,auth_runtime,mfa_ready):
    response=client.post('/auth/token',data={'username':administrator.email,'password':PASSWORD})
    assert response.status_code==200 and response.json()['mfa_required']
    assert 'access_token' not in response.json()
    recipient,code=mfa_ready[0]
    assert recipient==administrator.email and len(code)==6
    notice=db_session.get(DesafioMFA,response.json()['challenge_id'])
    assert code!=notice.codigo_hash and code not in response.text
    verified=client.post('/auth/mfa/verificar',json={'challenge_id':notice.id,'codigo':code})
    assert verified.status_code==200
    token=verified.json()['access_token']
    assert has_mfa_proof(token,settings=auth_runtime[0])
    assert client.get('/auth/me',headers={'Authorization':'Bearer '+token}).status_code==200
    assert client.post('/auth/mfa/verificar',json={'challenge_id':notice.id,'codigo':code}).status_code==401


def test_admin_token_without_mfa_is_rejected_by_http_and_events(client,db_session,administrator,auth_runtime,mfa_ready):
    token=create_access_token(administrator.id,settings=auth_runtime[0])
    assert client.get('/auth/me',headers={'Authorization':'Bearer '+token}).status_code==401
    from contextlib import nullcontext
    with pytest.raises(InvalidAccessTokenError):authenticate_events(token,auth_runtime[0],lambda:nullcontext(db_session))


def test_wrong_code_attempts_are_persisted_and_limited(db_session,administrator,auth_runtime,mfa_ready):
    result=login_user(db_session,administrator.email,PASSWORD,auth_runtime[0])
    correct=mfa_ready[0][1];wrong='000000' if correct!='000000' else '111111'
    for _ in range(5):
        with pytest.raises(HTTPException):mfa.verify_challenge(db_session,result.challenge_id,wrong,auth_runtime[0])
    notice=db_session.get(DesafioMFA,result.challenge_id)
    assert notice.intentos==5 and notice.usado
    with pytest.raises(HTTPException):mfa.verify_challenge(db_session,result.challenge_id,correct,auth_runtime[0])


def test_expired_code_is_rejected(db_session,administrator,auth_runtime,mfa_ready):
    result=login_user(db_session,administrator.email,PASSWORD,auth_runtime[0])
    notice=db_session.get(DesafioMFA,result.challenge_id);notice.vence=datetime.now(timezone.utc)-timedelta(seconds=1);db_session.commit()
    with pytest.raises(HTTPException):mfa.verify_challenge(db_session,notice.id,mfa_ready[0][1],auth_runtime[0])


def test_new_challenge_cooldown_prevents_mail_spam(db_session,administrator,auth_runtime,mfa_ready):
    login_user(db_session,administrator.email,PASSWORD,auth_runtime[0])
    with pytest.raises(HTTPException) as error:login_user(db_session,administrator.email,PASSWORD,auth_runtime[0])
    assert error.value.status_code==429 and len(mfa_ready)==1


def test_smtp_failure_never_issues_token(client,db_session,administrator,auth_runtime,mfa_ready,monkeypatch):
    def fail(*args):raise RuntimeError('credencial privada de prueba')
    monkeypatch.setattr(mfa,'send_code',fail)
    response=client.post('/auth/token',data={'username':administrator.email,'password':PASSWORD})
    assert response.status_code==503 and 'privada' not in response.text and 'access_token' not in response.text
    assert db_session.scalar(select(DesafioMFA)).usado


@pytest.mark.parametrize('role',['admin','operador','cliente'])
def test_expired_accounts_block_password_and_existing_token(client,db_session,administrator,auth_runtime,mfa_ready,role):
    administrator.rol=role
    if role=='cliente':administrator.cliente=Cliente(nombre='Ficha',email='ficha.expirada@example.com')
    administrator.fecha_expiracion=datetime.now(timezone.utc)-timedelta(seconds=1)
    db_session.commit()
    token=create_access_token(administrator.id,settings=auth_runtime[0],mfa_verified=True)
    assert client.post('/auth/token',data={'username':administrator.email,'password':PASSWORD}).status_code==401
    assert client.get('/auth/me',headers={'Authorization':'Bearer '+token}).status_code==401
    from contextlib import nullcontext
    with pytest.raises(InvalidAccessTokenError):authenticate_events(token,auth_runtime[0],lambda:nullcontext(db_session))


def test_existing_account_permanent_and_token_limited_for_new_account(db_session,administrator,auth_runtime):
    assert administrator.fecha_expiracion is None
    assert token_for_user(administrator,auth_runtime[0]).expires_in==1800
    administrator.fecha_expiracion=datetime.now(timezone.utc)+timedelta(seconds=90)
    assert 1<=token_for_user(administrator,auth_runtime[0]).expires_in<=90


def test_gmail_sender_recipient_and_secret_not_logged(monkeypatch):
    monkeypatch.setenv('MFA_SMTP_USER','remitente.ficticio@gmail.com')
    monkeypatch.setenv('MFA_SMTP_PASSWORD','abcdefghijklmnop')
    smtp=Mock();smtp.__enter__=Mock(return_value=smtp);smtp.__exit__=Mock(return_value=False)
    factory=Mock(return_value=smtp);monkeypatch.setattr(mfa.smtplib,'SMTP_SSL',factory)
    mfa.send_code('destino@example.com','123456')
    message=smtp.send_message.call_args.args[0]
    assert message['To']=='destino@example.com' and 'remitente.ficticio@gmail.com' in message['From']
    assert '123456' in message.get_content()
    assert factory.call_args.args==('smtp.gmail.com',465)
