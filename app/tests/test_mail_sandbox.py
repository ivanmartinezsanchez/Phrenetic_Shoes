"""El transporte simulado debe rechazar cualquier destino ajeno al Docker efímero."""
import pytest
from e2e.mail_runtime import guard


@pytest.mark.parametrize('key,value',[
    ('E2E_MAIL_SANDBOX','0'),('PHRENETIC_CONTAINER','0'),('DB_HOST','localhost'),
    ('DB_NAME','zapateria_dev'),('DB_USER','postgres'),
    ('E2E_MAIL_URL','https://api.resend.com')])
def test_mail_adapter_refuses_non_sandbox_targets(monkeypatch,key,value):
    valid={'E2E_MAIL_SANDBOX':'1','PHRENETIC_CONTAINER':'1','DB_HOST':'db',
           'DB_NAME':'phrenetic_container','DB_USER':'phrenetic_app',
           'E2E_MAIL_URL':'http://mailbox:8025'}
    for name,item in valid.items():monkeypatch.setenv(name,item)
    guard()
    monkeypatch.setenv(key,value)
    with pytest.raises(RuntimeError,match='exclusivas de pruebas'):guard()
