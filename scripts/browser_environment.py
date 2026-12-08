"""Instancia Docker efímera para preparar pruebas de navegador (#46)."""
import argparse
import json
import os
from pathlib import Path
import re
import socket
import shutil
import secrets
import yaml
import sys
import tempfile
import threading
from uuid import uuid4

import httpx2 as httpx

# También funciona al ejecutar python scripts/browser_environment.py.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.check_docker import DockerCheck, copy_source, redact


class BrowserEnvironment(DockerCheck):
    def __init__(self, root, output, mail=False):
        self.mail = mail
        super().__init__(root, output)
        self.project = "phrenetic-e2e-" + uuid4().hex
        self.image = "phrenetic-shoes:e2e-" + uuid4().hex
        self.report.update(project=self.project, image_tag=self.image)
        self.built = False
        self.temporary = None

    def start(self):
        self.output.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(prefix=self.project + "-")
        self.work = Path(self.temporary.name).resolve()
        assert self.work.parent == Path(tempfile.gettempdir()).resolve()
        assert self.work.name.startswith(self.project + "-")
        self.environment = {k:v for k,v in os.environ.items() if not k.startswith((
            "COMPOSE_", "DOCKER_HTTP_", "DOCKER_WS_", "DOCKER_MFA_", "DOCKER_NOTIFICATIONS_",
            "DB_", "JWT_", "MFA_", "NOTIFICATIONS_", "RESEND_", "CACHE_", "WS_"))}
        copy_source(self.root, self.work)
        (self.work / ".env").write_text("MFA_SMTP_USER=\nMFA_SMTP_PASSWORD=\n", encoding="utf-8")
        self.command([sys.executable, "-m", "app.container_setup"])
        self.private_values = [f.read_text(encoding="utf-8").strip()
                               for f in (self.work / ".docker/secrets").iterdir() if f.is_file()]
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            self.port = probe.getsockname()[1]
        self.url = f"http://127.0.0.1:{self.port}"
        (self.work / ".env.compose").write_text(
            f"DOCKER_HTTP_PORT={self.port}\nDOCKER_NOTIFICATIONS_ENABLED=false\n"
            f"DOCKER_WS_ALLOWED_ORIGINS='[\"{self.url}\"]'\n"
            "DOCKER_MFA_REQUIRED=false\nDOCKER_MFA_SMTP_USER=\n", encoding="utf-8")
        (self.work / "compose.ci.yaml").write_text("services:\n" + "".join(
            f"  {service}:\n    image: {self.image}\n" for service in ("api", "schema", "worker")), encoding="utf-8")
        if self.mail:
            self.configure_mail()
        # La copia y el contexto Docker solo contienen código y secretos efímeros.
        self.report["source_revision"] = self.command(["git", "-C", str(self.root), "rev-parse", "HEAD"])
        self.report["source_includes_working_tree"] = True
        self.report["url"] = self.url
        self.compose("config", "--quiet")
        self.compose("build", "api")
        self.built = True
        self.started = True
        self.compose("up", "-d", "db", "redis")
        self.compose("--profile", "setup", "run", "--rm", "schema")
        self.compose("up", "-d", "--wait", "--wait-timeout", "120", "api")
        with httpx.Client(base_url=self.url, timeout=15, trust_env=False) as client:
            assert client.get("/health").json() == {"status":"ok"}
            assert client.get("/app/").status_code == 200
            assert client.get("/docs").status_code == 200
            assert client.get("/openapi.json").status_code == 200
            assert client.get("/clientes").status_code == 401
        self.checked("API, interfaz, Swagger y rechazo de acceso sin sesión")
        probe_code = """from app.container_entrypoint import load_secrets
load_secrets()
from sqlalchemy import text
from app.db.session import get_engine
from app.config.settings import CacheSettings, MFASettings, NotificationSettings, EventSettings
from redis import Redis
with get_engine().connect() as c:
    assert c.scalar(text('select current_database()')) == 'phrenetic_container'
    assert c.scalar(text('select current_user')) == 'phrenetic_app'
    assert not c.scalar(text('select rolsuper from pg_roles where rolname=current_user'))
    assert c.scalar(text('select count(*) from usuarios')) == 0
assert MFASettings().MFA_REQUIRED == MAIL_MODE
assert NotificationSettings().NOTIFICATIONS_ENABLED == MAIL_MODE
assert EventSettings().WS_ENABLED
with Redis.from_url(CacheSettings().CACHE_REDIS_URL.get_secret_value()) as r:
    assert r.ping()
print('Base aislada vacía, rol limitado y Redis verificados. Correos reales desactivados.')
"""
        self.compose("exec", "-T", "api", "python", "-", input=probe_code.replace("MAIL_MODE", repr(self.mail)))
        self.checked("PostgreSQL exclusivo, rol limitado, Redis y configuración sin correo real")
        self.report["status"] = "passed"
        print("API temporal: " + self.url + "/app/", flush=True)

    def configure_mail(self):
        """Adaptadores de transporte exclusivos del Docker efímero."""
        harness = self.work / 'mailharness'
        harness.mkdir()
        shutil.copy2(self.root / 'e2e/mail_runtime.py', harness / 'mail_runtime.py')
        self.mailbox_token = secrets.token_urlsafe(32)
        self.private_values.append(self.mailbox_token)
        token_path = self.work / '.docker/secrets/test_mail_token'
        token_path.write_text(self.mailbox_token, encoding='utf-8')
        with socket.socket() as probe:
            probe.bind(('127.0.0.1', 0))
            port = probe.getsockname()[1]
        self.mailbox_url = f'http://127.0.0.1:{port}'
        config_path = self.work / 'compose.ci.yaml'
        config = yaml.safe_load(config_path.read_text(encoding='utf-8'))
        config['secrets'] = {'test_mail_token': {'file': '.docker/secrets/test_mail_token'}}
        mount = './mailharness:/srv/e2e:ro'
        variables = {'E2E_MAIL_SANDBOX': '1', 'E2E_MAIL_URL': 'http://mailbox:8025',
                     'E2E_MAIL_TOKEN_FILE': '/run/secrets/test_mail_token'}
        for name, old_secrets in [('api', ['app_db_password','jwt_secret','mfa_smtp_password']),
                                  ('worker', ['app_db_password','resend_api_key'])]:
            service = config['services'][name]
            service.update(command=['python','/srv/e2e/mail_runtime.py',name],
                           volumes=[mount], secrets=old_secrets+['test_mail_token'])
            service['environment'] = dict(variables, NOTIFICATIONS_ENABLED='true',
                NOTIFICATIONS_TEST_TO='orders@example.com', MFA_REQUIRED='true',
                MFA_SMTP_USER='ci-example@gmail.com')
            service['depends_on'] = {'mailbox': {'condition': 'service_healthy'}}
        config['services']['mailbox'] = {
            'image': self.image, 'command': ['python','/srv/e2e/mail_runtime.py','inbox'],
            'read_only': True, 'tmpfs': ['/tmp'], 'cap_drop': ['ALL'],
            'security_opt': ['no-new-privileges:true'], 'volumes': [mount],
            'environment': variables, 'secrets': ['test_mail_token'],
            'ports': [f'127.0.0.1:{port}:8025'],
            'healthcheck': {'test': ['CMD','python','-c',
                "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8025/health')"],
                'interval': '2s', 'timeout': '3s', 'retries': 20}}
        self.environment['RESEND_API_KEY'] = 're_' + 'x'*32
        config_path.write_text(yaml.safe_dump(config), encoding='utf-8')
        self.report['mail_transport'] = 'in-memory sandbox; email transports replaced; fictitious credentials only'

    def close(self):
        assert re.fullmatch(r"phrenetic-e2e-[0-9a-f]{32}", self.project)
        try:
            if self.started:
                self.compose("down", "--volumes", "--remove-orphans", timeout=90)
                remaining = self.command(["docker", "volume", "ls", "--filter",
                    "label=com.docker.compose.project=" + self.project, "--format", "{{.Name}}"])
                if remaining:
                    raise RuntimeError("Persisten volúmenes del entorno de pruebas")
            if self.built:
                self.command(["docker", "image", "rm", self.image], timeout=30)
            self.report["cleanup"] = "passed"
        except Exception as error:
            self.report.update(status="failed", cleanup="failed",
                               cleanup_error=redact(str(error), self.private_values))
        finally:
            if self.temporary is not None:
                self.temporary.cleanup()
            (self.output / "resultado.json").write_text(json.dumps(self.report, ensure_ascii=False, indent=2), encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", action="store_true", help="Mantener abierto hasta Ctrl+C")
    parser.add_argument("--output", type=Path, default=Path(".docker/e2e-results"))
    args = parser.parse_args(argv)
    env = BrowserEnvironment(Path(__file__).resolve().parents[1], args.output)
    try:
        env.start()
        if args.serve:
            print("Solo pruebas locales. Ctrl+C cerrará y limpiará esta instancia.", flush=True)
            threading.Event().wait()
    except KeyboardInterrupt:
        print("Cerrando el entorno temporal.", flush=True)
    except Exception as error:
        env.report.update(status="failed", error=redact(str(error), env.private_values))
        print("ERROR: " + env.report["error"], file=sys.stderr)
    finally:
        env.close()
    return 0 if env.report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
