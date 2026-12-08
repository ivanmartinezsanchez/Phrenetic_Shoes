"""Protecciones del entorno efímero; sin Docker en estos casos."""
import json
import pytest
from scripts.browser_environment import BrowserEnvironment


def test_invalid_project_cannot_trigger_cleanup(tmp_path, monkeypatch):
    env=BrowserEnvironment(tmp_path,tmp_path/'results')
    env.project='phrenetic-shoes'
    calls=[]
    monkeypatch.setattr(env,'compose',lambda *a,**kw:calls.append(a))
    with pytest.raises(AssertionError): env.close()
    assert calls==[]


def test_cleanup_targets_own_resources_and_checks_remaining_volumes(tmp_path,monkeypatch):
    out=tmp_path/'results';out.mkdir()
    env=BrowserEnvironment(tmp_path,out);env.started=True;env.built=True
    calls=[]
    monkeypatch.setattr(env,'compose',lambda *a,**kw:calls.append(a))
    def command(args,**kw):
        calls.append(args)
        return ''
    monkeypatch.setattr(env,'command',command)
    env.close()
    assert ('down','--volumes','--remove-orphans') in calls
    assert any('label=com.docker.compose.project='+env.project in c for c in calls)
    assert ['docker','image','rm',env.image] in calls
    assert json.loads((out/'resultado.json').read_text())['cleanup']=='passed'


def test_failed_cleanup_is_reported_without_secrets(tmp_path,monkeypatch):
    out=tmp_path/'results';out.mkdir()
    env=BrowserEnvironment(tmp_path,out);env.started=True
    env.private_values=['credencial-efimera']
    def fail(*a,**kw):raise RuntimeError('fallo credencial-efimera')
    monkeypatch.setattr(env,'compose',fail)
    env.close()
    report=json.loads((out/'resultado.json').read_text())
    assert report['status']=='failed' and report['cleanup']=='failed'
    assert 'credencial-efimera' not in report['cleanup_error']
