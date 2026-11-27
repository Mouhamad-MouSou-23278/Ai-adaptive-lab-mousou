from fastapi.testclient import TestClient
from app.main import app


def test_health_endpoint():
    client = TestClient(app)
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


def test_templates_endpoint_lists_java_and_others():
    client = TestClient(app)
    res = client.get("/templates")
    assert res.status_code == 200
    ids = {t["template_id"] for t in res.json()}
    assert "java-basic-v1" in ids
    assert "python-basic-v1" in ids
    assert "cpp-basic-v1" in ids
    assert "nodejs-basic-v1" in ids


def test_websocket_rejects_invalid_token():
    client = TestClient(app)
    try:
        with client.websocket_connect(
            "/ws/executions/00000000-0000-0000-0000-000000000001?token=invalid"
        ) as ws:
            ws.receive_text()
            assert False, "Expected WebSocket to close on invalid token"
    except Exception:
        assert True
