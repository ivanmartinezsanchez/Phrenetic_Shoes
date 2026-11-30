import json,os
from app.container_entrypoint import load_secrets
load_secrets()
from pathlib import Path
import httpx2 as httpx
from sqlalchemy import select,text
from app.db.session import get_session_factory
from app.modelos import Usuario
from app.utils.passwords import hash_password
from websockets.sync.client import connect

assert os.getuid()==10001
for name in ('.env','.venv','.git','.docker','app/tests','database/002_datos_ejemplo.sql'):
    assert not (Path('/srv/phrenetic')/name).exists(),name
assert not Path('/run/secrets/resend_api_key').exists()
with get_session_factory()() as session:
    assert session.scalar(text('SELECT current_database()'))=='phrenetic_container'
    assert not session.scalar(text("SELECT rolsuper FROM pg_roles WHERE rolname=current_user"))
    assert not session.scalar(text("SELECT has_schema_privilege(current_user,'public','CREATE')"))
    session.add(Usuario(nombre='Admin ficticio Docker',email='docker-smoke@example.com',password_hash=hash_password('ClaveSoloFicticiaDocker2026!'),rol='operador'))
    session.commit()
with httpx.Client(base_url='http://127.0.0.1:8000') as client:
    login=client.post('/auth/token',data={'username':'docker-smoke@example.com','password':'ClaveSoloFicticiaDocker2026!'})
    assert login.status_code==200
    client.headers['Authorization']='Bearer '+login.json()['access_token']
    assert client.get('/app/').status_code==200
    assert client.get('/docs').status_code==200
    assert client.get('/app/assets/phreneticshoes-logo.png').status_code==200
    assert client.get('/app/.env').status_code==404
    customer=client.post('/clientes',json={'nombre':'Persona ficticia Docker','email':'docker-persona@example.com'}).json()
    product=client.post('/productos',json={'nombre':'CristianVarela','precio':'49.90'}).json()
    variant=client.post('/variantes',json={'producto_id':product['id'],'talla':'38','color':'verde','stock':10}).json()
    assert variant['sku']=='VAR-38-VER'
    order_response=client.post('/pedidos',json={'cliente_id':customer['id'],'lineas':[{'variante_id':variant['id'],'cantidad':2}]})
    assert order_response.status_code==201,order_response.status_code
    order=order_response.json()
    assert str(order['total'])=='99.80'
    assert client.get('/variantes/'+str(variant['id'])).json()['stock']==8
    assert client.post('/pedidos/'+str(order['id'])+'/cancelar').status_code==200
    assert client.get('/variantes/'+str(variant['id'])).json()['stock']==10
    assert client.delete('/variantes/'+str(variant['id'])).status_code==200
    assert client.post('/variantes/'+str(variant['id'])+'/reactivar').status_code==200
    origin=json.loads(os.environ['WS_ALLOWED_ORIGINS'])[0]
    with connect('ws://127.0.0.1:8000/ws/eventos',origin=origin) as socket:
        socket.send(json.dumps({'tipo':'autenticar','token':login.json()['access_token']}))
        assert json.loads(socket.recv(timeout=5))['tipo']=='conexion.lista'
        response=client.post('/variantes/'+str(variant['id'])+'/reposiciones',json={'cantidad':1})
        assert response.status_code==200
        events=[json.loads(socket.recv(timeout=5)),json.loads(socket.recv(timeout=5))]
        assert any(e['tipo']=='stock.actualizado' for e in events)
print('Docker funcional: usuario no-root, rol limitado, login, interfaz, Swagger, CRUD, pedido, devolución, reactivación y WebSocket correctos.')


# Recorrido MFA dentro de la imagen, con PostgreSQL real y SMTP sustituido.
from unittest.mock import patch
from fastapi.testclient import TestClient
from app.main import app
from datetime import datetime,timedelta,timezone
with TestClient(app) as api:
    signup=api.post('/auth/registro',json={'nombre':'Admin temporal ficticio','email':'mfa-docker@example.com','password':'OtraClaveFicticiaDocker2026!','rol':'admin'})
    assert signup.status_code==201
    assert signup.json()['fecha_expiracion'] is not None
    sent=[]
    with patch('app.services.mfa.send_code',side_effect=lambda recipient,code:sent.append((recipient,code))):
        challenge=api.post('/auth/token',data={'username':'mfa-docker@example.com','password':'OtraClaveFicticiaDocker2026!'})
    assert challenge.status_code==200 and challenge.json()['mfa_required'] is True
    assert 'access_token' not in challenge.json()
    assert sent[0][0]=='mfa-docker@example.com'
    verified=api.post('/auth/mfa/verificar',json={'challenge_id':challenge.json()['challenge_id'],'codigo':sent[0][1]})
    assert verified.status_code==200
    token=verified.json()['access_token']
    headers={'Authorization':'Bearer '+token}
    assert api.get('/auth/me',headers=headers).status_code==200
    assert api.post('/auth/mfa/verificar',json={'challenge_id':challenge.json()['challenge_id'],'codigo':sent[0][1]}).status_code==401
    with get_session_factory()() as session:
        account=session.scalar(select(Usuario).where(Usuario.email=='mfa-docker@example.com'))
        account.fecha_expiracion=datetime.now(timezone.utc)-timedelta(seconds=1)
        session.commit()
    assert api.get('/auth/me',headers=headers).status_code==401
print('Docker MFA: registro temporal, destinatario, desafío sin JWT, código, uso único y caducidad verificados; sin envío real.')
