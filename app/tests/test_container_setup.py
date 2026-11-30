from pathlib import Path
from types import SimpleNamespace

import pytest
from app.container_setup import prepare
from app.container_entrypoint import load_secrets


def test_local_setup_preserves_existing_configuration_and_credentials(tmp_path):
    prepare(tmp_path)
    folder=tmp_path/'.docker/secrets'
    before={p.name:p.read_text() for p in folder.iterdir()}
    assert len(set(before[name] for name in ("postgres_password","app_db_password","jwt_secret")))==3
    assert all(len(before[name].strip())>=32 for name in ("postgres_password","app_db_password","jwt_secret"))
    assert before["mfa_smtp_password"].strip()==""
    config=tmp_path/'.env.compose'
    config.write_text('DOCKER_HTTP_PORT=8999\n',encoding='utf-8')
    prepare(tmp_path)
    assert {p.name:p.read_text() for p in folder.iterdir()}==before
    assert config.read_text().startswith('DOCKER_HTTP_PORT=8999\n')
    assert 'DOCKER_MFA_REQUIRED=true' in config.read_text()


def test_secrets_are_loaded_only_for_supported_variables(tmp_path):
    path=tmp_path/'secret';path.write_text('valor-ficticio\n',encoding='utf-8')
    env={'DB_PASSWORD_FILE':str(path),'OTHER_FILE':str(tmp_path/'no-existe')}
    load_secrets(env)
    assert env['DB_PASSWORD']=='valor-ficticio'
    assert 'OTHER' not in env


@pytest.mark.parametrize('value',['','\n','dato\nprivado','dato\x00privado'])
def test_invalid_secret_fails_without_including_value(tmp_path,value):
    path=tmp_path/'secret';path.write_text(value,encoding='utf-8')
    with pytest.raises(ValueError) as error:load_secrets({'DB_PASSWORD_FILE':str(path)})
    assert str(error.value)=='Secreto vacío o inválido'


def test_missing_secret_does_not_silently_fall_back(tmp_path):
    with pytest.raises(FileNotFoundError):load_secrets({'DB_PASSWORD_FILE':str(tmp_path/'missing'),'DB_PASSWORD':'anterior'})


def test_container_schema_command_refuses_native_database(monkeypatch):
    from app.db import prepare_container as command
    monkeypatch.setenv('PHRENETIC_CONTAINER','1')
    monkeypatch.setattr(command,'Settings',lambda:SimpleNamespace(DB_HOST='localhost',DB_NAME='phrenetic_dev',DB_USER='postgres'))
    monkeypatch.setattr(command.psycopg,'connect',lambda *a,**kw:pytest.fail('No debe conectar al PostgreSQL nativo'))
    assert command.main(['--apply'])==1


def test_container_schema_command_requires_apply():
    from app.db.prepare_container import main
    with pytest.raises(SystemExit) as error:main([])
    assert error.value.code==2


def test_smtp_runtime_secret_is_copied_locally_and_never_overwritten(tmp_path):
    local=tmp_path/'.env'
    local.write_text('MFA_SMTP_USER=ficticio@gmail.com\nMFA_SMTP_PASSWORD=clave-ficticia-de-prueba\n',encoding='utf-8')
    prepare(tmp_path)
    secret=tmp_path/'.docker/secrets/mfa_smtp_password'
    assert secret.read_text().strip()=='clave-ficticia-de-prueba'
    env={'MFA_SMTP_PASSWORD_FILE':str(secret)}
    load_secrets(env)
    assert env['MFA_SMTP_PASSWORD']=='clave-ficticia-de-prueba'
    local.write_text('MFA_SMTP_USER=otro@gmail.com\nMFA_SMTP_PASSWORD=otra-clave-ficticia\n',encoding='utf-8')
    prepare(tmp_path)
    assert secret.read_text().strip()=='clave-ficticia-de-prueba'
    assert 'DOCKER_MFA_SMTP_USER=ficticio@gmail.com' in (tmp_path/'.env.compose').read_text()


def test_missing_smtp_configuration_does_not_break_other_container_commands(tmp_path):
    prepare(tmp_path)
    env={'MFA_SMTP_PASSWORD_FILE':str(tmp_path/'.docker/secrets/mfa_smtp_password')}
    load_secrets(env)
    assert env['MFA_SMTP_PASSWORD']==''
