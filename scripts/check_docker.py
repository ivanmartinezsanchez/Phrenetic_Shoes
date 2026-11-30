"""Comprobar Docker con una copia, proyecto y volumen exclusivos de esta ejecución."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
from uuid import uuid4


def redact(text, secrets=()):
    for value in secrets:
        if value:
            text = text.replace(value, '[REDACTED]')
    return re.sub(r'\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+', '[JWT REDACTED]', text)


def copy_source(root, destination):
    for name in ('Dockerfile', '.dockerignore', 'compose.yaml', 'requirements.txt'):
        shutil.copyfile(root / name, destination / name)
    for name in ('app', 'frontend', 'database'):
        shutil.copytree(root / name, destination / name,
                        ignore=shutil.ignore_patterns('__pycache__', '*.pyc', '.env*', '*.pem', '*.key'))
    assert not (destination / '.env').exists()
    assert not (destination / '.docker').exists()


class DockerCheck:
    def __init__(self, root, output):
        self.root = Path(root).resolve()
        self.output = Path(output).resolve()
        self.project = 'phrenetic-ci-' + uuid4().hex
        self.image = 'phrenetic-shoes:ci-' + uuid4().hex
        self.private_values = []
        self.started = False
        self.report = {'status': 'running', 'project': self.project, 'image_tag': self.image, 'checks': []}

    def command(self, args, *, input=None, timeout=600):
        result = subprocess.run(args, cwd=self.work, input=input, capture_output=True,
                                text=True, encoding='utf-8', errors='replace', timeout=timeout,
                                env=self.environment)
        if result.returncode:
            detail = redact((result.stdout + '\n' + result.stderr)[-6000:], self.private_values)
            raise RuntimeError('Comando fallido: ' + ' '.join(args[:4]) + '\n' + detail)
        return result.stdout.strip()

    def compose(self, *args, **kwargs):
        return self.command(['docker', 'compose', '-p', self.project,
                             '--env-file', '.env.compose', '-f', 'compose.yaml',
                             '-f', 'compose.ci.yaml', *args], **kwargs)

    def checked(self, name):
        self.report['checks'].append(name)
        print('CORRECTO: ' + name, flush=True)

    def run(self):
        self.output.mkdir(parents=True, exist_ok=True)
        temporary = tempfile.TemporaryDirectory(prefix=self.project + '-')
        self.work = Path(temporary.name).resolve()
        # Validar el destino absoluto antes de la limpieza recursiva de TemporaryDirectory.
        assert self.work.parent == Path(tempfile.gettempdir()).resolve()
        assert self.work.name.startswith(self.project + '-')
        self.environment = dict(os.environ)
        for key in list(self.environment):
            if key.startswith(('COMPOSE_', 'DOCKER_HTTP_', 'DOCKER_WS_', 'DOCKER_MFA_',
                               'DOCKER_NOTIFICATIONS_', 'MFA_', 'NOTIFICATIONS_', 'RESEND_')):
                self.environment.pop(key)
        try:
            copy_source(self.root, self.work)
            # Identidad ficticia; nunca se lee ni copia el .env del usuario.
            (self.work / '.env').write_text('MFA_SMTP_USER=ci-example@gmail.com\nMFA_SMTP_PASSWORD=solo-ficticia-ci-sin-envios\n', encoding='utf-8')
            self.command([sys.executable, '-m', 'app.container_setup'])
            self.private_values = [f.read_text(encoding='utf-8').strip()
                                   for f in (self.work / '.docker/secrets').iterdir() if f.is_file()]
            with socket.socket() as probe:
                probe.bind(('127.0.0.1', 0))
                port = probe.getsockname()[1]
            (self.work / '.env.compose').write_text(
                f'DOCKER_HTTP_PORT={port}\nDOCKER_NOTIFICATIONS_ENABLED=false\n'
                f'DOCKER_WS_ALLOWED_ORIGINS=\'["http://127.0.0.1:{port}"]\'\n'
                'DOCKER_MFA_REQUIRED=true\nDOCKER_MFA_SMTP_USER=ci-example@gmail.com\n', encoding='utf-8')
            (self.work / 'compose.ci.yaml').write_text(
                'services:\n' + ''.join(f'  {service}:\n    image: {self.image}\n' for service in ('api', 'schema', 'worker')),
                encoding='utf-8')
            revision = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=self.root, capture_output=True, text=True, check=True).stdout.strip()
            self.report['checkout_revision'] = revision
            self.report['event_revision'] = os.environ.get('GITHUB_SHA', revision)
            self.compose('config', '--quiet')
            self.compose('build', 'api')
            self.report['image_id'] = self.command(['docker', 'image', 'inspect', self.image, '--format', '{{.Id}}'])
            self.checked('Construcción de imagen desde copia sin secretos personales')
            self.started = True
            self.compose('up', '-d', 'db', 'redis')
            self.compose('--profile', 'setup', 'run', '--rm', 'schema')
            self.compose('up', '-d', '--wait', '--wait-timeout', '120', 'api')
            self.checked('Healthchecks de API, PostgreSQL, esquema MFA y Redis')
            smoke = (self.root / 'scripts/docker_smoke.py').read_text(encoding='utf-8')
            self.compose('exec', '-T', 'api', 'python', '-', input=smoke)
            self.checked('Interfaz, Swagger, permisos, CRUD, pedidos, WebSocket y MFA simulado')
            before = self.compose('exec', '-T', 'db', 'psql', '-U', 'postgres', '-d', 'phrenetic_container', '-Atc', 'SELECT count(*) FROM clientes;')
            self.compose('down')
            self.compose('up', '-d', '--wait', '--wait-timeout', '120', 'db', 'redis', 'api')
            self.compose('--profile', 'setup', 'run', '--rm', 'schema')
            after = self.compose('exec', '-T', 'db', 'psql', '-U', 'postgres', '-d', 'phrenetic_container', '-Atc', 'SELECT count(*) FROM clientes;')
            if not (before == after and int(after) > 0):
                raise RuntimeError('No se han conservado los datos de prueba')
            self.checked('Persistencia tras recrear contenedores y preparación repetida')
            self.report['status'] = 'passed'
            return 0
        except Exception as error:
            self.report['status'] = 'failed'
            self.report['error'] = redact(str(error), self.private_values)
            if self.started:
                try:
                    log = self.compose('logs', '--no-color', '--tail', '60', 'api', 'db', 'redis')
                    (self.output / 'diagnostico.log').write_text(redact(log, self.private_values), encoding='utf-8')
                except Exception:
                    pass
            print('ERROR: ' + self.report['error'], file=sys.stderr, flush=True)
            return 1
        finally:
            # El nombre es generado por esta instancia; nunca limpiar el Compose normal.
            assert re.fullmatch(r'phrenetic-ci-[0-9a-f]{32}', self.project)
            try:
                if self.started:
                    self.compose('down', '--volumes', '--remove-orphans', timeout=90)
                    remaining = self.command(['docker', 'volume', 'ls', '--filter', 'label=com.docker.compose.project=' + self.project, '--format', '{{.Name}}'])
                    if remaining:
                        raise RuntimeError('Quedan volúmenes del proyecto de pruebas')
                self.command(['docker', 'image', 'rm', self.image], timeout=30)
                self.report['cleanup'] = 'passed'
            except Exception as error:
                self.report['cleanup'] = 'failed'
                self.report['cleanup_error'] = redact(str(error), self.private_values)
                self.report['status'] = 'failed'
            (self.output / 'resultado.json').write_text(json.dumps(self.report, ensure_ascii=False, indent=2), encoding='utf-8')
            temporary.cleanup()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path('.docker/ci-results'))
    args = parser.parse_args(argv)
    check = DockerCheck(Path(__file__).resolve().parents[1], args.output)
    result = check.run()
    return 1 if check.report['status'] != 'passed' else result


if __name__ == '__main__':
    raise SystemExit(main())
