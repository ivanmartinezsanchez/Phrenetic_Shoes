from fastapi.testclient import TestClient

from app.main import app


def test_health_and_api_documentation():
    with TestClient(app) as client:
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
        assert client.get("/docs").status_code == 200
        specification = client.get("/openapi.json")
        assert specification.status_code == 200
        assert "/health" in specification.json()["paths"]
