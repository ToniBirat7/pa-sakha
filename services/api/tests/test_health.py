from fastapi.testclient import TestClient

from pa_sakha_api.app import create_app
from pa_sakha_core.settings import Settings


def test_health_reports_ok_and_environment() -> None:
    client = TestClient(create_app(Settings(environment="test")))
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "environment": "test"}
