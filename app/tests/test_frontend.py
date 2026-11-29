"""Contrato HTTP del frontend: rutas, cabeceras y límites de exposición."""

import pytest


def test_frontend_entry_serves_login_without_changing_openapi(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.url.path == "/app/"
    assert '<html lang="es">' in response.text
    assert 'autocomplete="current-password"' in response.text
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"
    policy = response.headers["content-security-policy"]
    assert "script-src 'self'" in policy and "frame-ancestors 'none'" in policy
    specification = client.get("/openapi.json").json()
    operations = sum(method in {"get", "post", "put", "delete", "patch"}
                     for item in specification["paths"].values() for method in item)
    assert operations == 29


@pytest.mark.parametrize("path,mime", [
    ("assets/phreneticshoes-logo.png", "image/png"), ("assets/phrenetic-lion.png", "image/png"), ("css/styles.css", "text/css"), ("js/app.js", "javascript"),
    ("js/auth.js", "javascript"), ("js/api.js", "javascript"), ("js/format.js", "javascript"), ("js/clients.js", "javascript"), ("js/dialogs.js", "javascript"), ("js/catalog.js", "javascript"), ("js/stock.js", "javascript"), ("js/orders.js", "javascript"), ("js/live.js", "javascript"),
])
def test_frontend_assets_have_correct_mime_and_no_store(client, path, mime):
    response = client.get("/app/" + path)
    assert response.status_code == 200
    assert mime in response.headers["content-type"]
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("path", ["/app/.env", "/app/%2e%2e/.env", "/app/app/config/settings.py", "/app/database/001_esquema.sql"])
def test_frontend_does_not_serve_private_or_backend_files(client, path):
    assert client.get(path).status_code == 404


def test_frontend_does_not_make_business_endpoints_public(client, auth_runtime):
    assert client.get("/app/").status_code == 200
    for path in ("/auth/me", "/clientes", "/productos", "/pedidos"):
        assert client.get(path).status_code == 401


def test_frontend_element_ids_are_unique(client):
    from collections import Counter
    from html.parser import HTMLParser

    class ElementIds(HTMLParser):
        def __init__(self):
            super().__init__()
            self.ids = []

        def handle_starttag(self, tag, attrs):
            self.ids.extend(value for key, value in attrs if key == "id")

    parser = ElementIds()
    parser.feed(client.get("/app/").text)
    assert [value for value, count in Counter(parser.ids).items() if count > 1] == []
