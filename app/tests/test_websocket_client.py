import io
import json
import logging
import urllib.error
from unittest.mock import Mock

import pytest

from app.commands import escuchar_eventos as command
from app.utils.logger import SafeServerErrorFilter


@pytest.fixture
def interactive(monkeypatch):
    monkeypatch.setattr(command.sys, "stdin", Mock(isatty=lambda: True))
    monkeypatch.setattr(command.getpass, "getpass", lambda prompt: "token-ficticio-solo-tests")


def test_client_requires_interactive_terminal(monkeypatch):
    monkeypatch.setattr(command.sys, "stdin", Mock(isatty=lambda: False))
    assert command.main() == 2


def test_client_rejects_empty_token(interactive, monkeypatch):
    monkeypatch.setattr(command.getpass, "getpass", lambda prompt: "")
    assert command.main() == 2


def test_client_refuses_visible_token_fallback(interactive, monkeypatch):
    monkeypatch.setattr(command.getpass, "getpass", Mock(side_effect=command.getpass.GetPassWarning()))
    assert command.main() == 2


def test_client_retries_bounded_without_printing_token(interactive, monkeypatch, capsys):
    connect = Mock(side_effect=OSError("private-connection-details"))
    sleep = Mock()
    monkeypatch.setattr(command, "connect", connect)
    monkeypatch.setattr(command.time, "sleep", sleep)
    assert command.main() == 1
    assert connect.call_count == 6 and sleep.call_count == 5
    assert all(0 <= call.args[0] <= 30 for call in sleep.call_args_list)
    assert "token-ficticio" not in capsys.readouterr().out


def test_recovery_uses_authorized_api_without_printing_details(monkeypatch, capsys):
    requests = []
    def response(request, timeout):
        requests.append(request)
        return io.BytesIO(b'{"total":2,"items":[{"email":"private@example.com"}]}')
    monkeypatch.setattr(command.urllib.request, "urlopen", response)
    command.recover_state("token-ficticio")
    assert len(requests) == 2
    assert all(request.get_header("Authorization") == "Bearer token-ficticio" for request in requests)
    output = capsys.readouterr().out
    assert "2 coincidencias" in output
    assert "private@example.com" not in output and "token-ficticio" not in output


def test_recovery_handles_expired_session(monkeypatch, capsys):
    monkeypatch.setattr(command.urllib.request, "urlopen", Mock(side_effect=urllib.error.HTTPError(command.API, 401, "private", {}, None)))
    command.recover_state("token-ficticio")
    assert "HTTP 401" in capsys.readouterr().out


def test_client_recovers_state_after_connection_and_catalog_notice(interactive, monkeypatch):
    class Socket:
        def send(self, raw):
            assert json.loads(raw)["tipo"] == "autenticar"
        def recv(self, timeout):
            return '{"tipo":"conexion.lista","recuperar_estado":true}'
        def __iter__(self):
            yield '{"tipo":"catalogo.actualizado"}'
            raise KeyboardInterrupt()
    connection = Mock()
    connection.__enter__ = Mock(return_value=Socket())
    connection.__exit__ = Mock(return_value=False)
    monkeypatch.setattr(command, "connect", Mock(return_value=connection))
    recover = Mock()
    monkeypatch.setattr(command, "recover_state", recover)
    assert command.main() == 130
    assert recover.call_count == 2


def test_websocket_server_logs_do_not_include_query_tokens():
    record = logging.LogRecord("uvicorn.error", logging.INFO, "", 0,
        '%s - "WebSocket %s" [accepted]', ("client", "/ws/eventos?token=private-value"), None)
    assert SafeServerErrorFilter().filter(record)
    assert "private-value" not in record.getMessage()
    assert "?" not in record.getMessage()
