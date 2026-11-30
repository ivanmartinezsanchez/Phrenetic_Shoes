"""Fallos y aislamiento del comprobador, sin arrancar Docker en estos casos."""
import json
from pathlib import Path
import pytest
from scripts.check_docker import DockerCheck, copy_source, redact


def test_diagnostics_redact_mounted_secrets_and_jwt():
    value='eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.firma-ficticia'
    result=redact('secreto-ficticio '+value, ['secreto-ficticio'])
    assert 'secreto-ficticio' not in result and value not in result
    assert '[REDACTED]' in result and '[JWT REDACTED]' in result


def test_copy_never_reads_host_env_or_private_docker_files(tmp_path):
    source=tmp_path/'source';source.mkdir()
    for name in ('Dockerfile','.dockerignore','compose.yaml','requirements.txt'):
        (source/name).write_text('ejemplo',encoding='utf-8')
    for name in ('app','frontend','database'):
        (source/name).mkdir()
        (source/name/'archivo.txt').write_text('código',encoding='utf-8')
    (source/'.env').write_text('NO_COPIAR=privado',encoding='utf-8')
    (source/'.docker').mkdir()
    (source/'.docker'/'secret').write_text('privado',encoding='utf-8')
    (source/'app'/'.env').write_text('privado',encoding='utf-8')
    destination=tmp_path/'copy';destination.mkdir()
    copy_source(source,destination)
    assert not (destination/'.env').exists()
    assert not (destination/'.docker').exists()
    assert not (destination/'app'/'.env').exists()
    assert (destination/'app'/'archivo.txt').read_text(encoding='utf-8')=='código'


def test_failed_smoke_returns_failure_cleans_own_resources_and_saves_report(tmp_path,monkeypatch):
    check=DockerCheck(tmp_path,tmp_path/'results')
    calls=[]
    monkeypatch.setattr('scripts.check_docker.copy_source',lambda root,dest:None)
    def command(args,**kwargs):
        if args[:2]==['git','rev-parse']:
            return 'revision-ficticia'
        if args[0].endswith('python.exe') or 'app.container_setup' in args:
            folder=check.work/'.docker/secrets';folder.mkdir(parents=True)
            (folder/'dummy').write_text('secreto-efimero',encoding='utf-8')
        return ''
    monkeypatch.setattr(check,'command',command)
    # git rev-parse is intentionally a direct read of the source checkout.
    monkeypatch.setattr('scripts.check_docker.subprocess.run',lambda *a,**kw:type('Result',(),{'stdout':'revision-ficticia\n'})())
    def compose(*args,**kwargs):
        calls.append(args)
        if args[:3]==('exec','-T','api'):
            raise RuntimeError('Fallo ficticio secreto-efimero')
        return ''
    monkeypatch.setattr(check,'compose',compose)
    assert check.run()==1
    assert ('down','--volumes','--remove-orphans') in calls
    assert not check.work.exists()
    report=json.loads((tmp_path/'results/resultado.json').read_text(encoding='utf-8'))
    assert report['status']=='failed' and report['cleanup']=='passed'
    assert 'secreto-efimero' not in report['error']


def test_cleanup_failure_is_recorded_as_failed_verification(tmp_path,monkeypatch):
    check=DockerCheck(tmp_path,tmp_path/'results')
    monkeypatch.setattr('scripts.check_docker.copy_source',lambda *a:(_ for _ in ()).throw(RuntimeError('fallo inicial')))
    monkeypatch.setattr(check,'command',lambda *a,**kw:(_ for _ in ()).throw(RuntimeError('fallo limpieza')))
    assert check.run()==1
    report=json.loads((tmp_path/'results/resultado.json').read_text(encoding='utf-8'))
    assert report['status']=='failed' and report['cleanup']=='failed'
