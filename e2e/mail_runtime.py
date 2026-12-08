"""Transporte de pruebas: buzón en memoria, sin proveedores ni credenciales reales."""
import hmac
import json
import os
from pathlib import Path
import sys
import threading
from uuid import uuid4
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def token():
    return Path(os.environ['E2E_MAIL_TOKEN_FILE']).read_text().strip()


def guard():
    expected={'E2E_MAIL_SANDBOX':'1','PHRENETIC_CONTAINER':'1','DB_HOST':'db',
              'DB_NAME':'phrenetic_container','DB_USER':'phrenetic_app',
              'E2E_MAIL_URL':'http://mailbox:8025'}
    if any(os.getenv(k)!=v for k,v in expected.items()):
        raise RuntimeError('El adaptador exige la base y red exclusivas de pruebas')


def inbox():
    messages=[];lock=threading.Lock()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass
        def reply(self,status,data):
            body=json.dumps(data).encode()
            self.send_response(status);self.send_header('Content-Type','application/json')
            self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
        def authorized(self):
            return hmac.compare_digest(self.headers.get('Authorization',''),'Bearer '+token())
        def do_GET(self):
            if self.path=='/health':return self.reply(200,{'status':'ok'})
            if not self.authorized():return self.reply(401,{})
            if self.path!='/messages':return self.reply(404,{})
            with lock:self.reply(200,messages)
        def do_POST(self):
            if not self.authorized():return self.reply(401,{})
            length=int(self.headers.get('Content-Length','0'))
            if self.path!='/messages' or not 0<length<=65536:return self.reply(400,{})
            data=json.loads(self.rfile.read(length))
            with lock:
                existing=next((m for m in messages if data.get('key') and m.get('key')==data['key']),None)
                if existing:return self.reply(200,{'id':existing['id']})
                if len(messages)>=1000:return self.reply(507,{})
                data['id']=str(uuid4());messages.append(data)
                self.reply(201,{'id':data['id']})
    ThreadingHTTPServer(('0.0.0.0',8025),Handler).serve_forever()


def run(mode):
    guard()
    # El script se monta fuera de la raíz importable de la aplicación.
    sys.path.insert(0,'/srv/phrenetic')
    from app.container_entrypoint import load_secrets
    load_secrets()
    import httpx2 as httpx
    def capture(data):
        with httpx.Client(trust_env=False,timeout=5) as client:
            response=client.post(os.environ['E2E_MAIL_URL']+'/messages',json=data,
                                 headers={'Authorization':'Bearer '+token()})
            response.raise_for_status()
            return response.json()['id']
    def capture_mfa(recipient,code):
        if not recipient.endswith('@example.com'):raise RuntimeError('Destinatario no ficticio')
        capture({'kind':'mfa','to':recipient,'code':code})
    def capture_order(payload,key,settings,**kwargs):
        if not settings.NOTIFICATIONS_ENABLED or payload.get('to')!=['orders@example.com']:
            raise RuntimeError('Destino de pruebas incorrecto')
        return capture({'kind':'order','payload':payload,'key':key})
    import app.services.mfa as mfa
    import app.services.notifications as notifications
    mfa.send_code=capture_mfa
    notifications.send_resend=capture_order
    if mode=='api':
        import uvicorn
        uvicorn.run('app.main:app',host='0.0.0.0',port=8000,ws_max_size=4096)
    else:
        from app.deliver_notifications import main
        raise SystemExit(main(['--send','--limit','20']))


if __name__=='__main__':
    mode=sys.argv[1]
    if mode=='inbox':inbox()
    elif mode in ('api','worker'):run(mode)
    else:raise SystemExit('Modo no permitido')
