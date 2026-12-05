from fastapi.testclient import TestClient

from brahma_connect.gateway.server import BrahmaGateway, BrahmaGatewayConfig


def _gateway(tmp_path):
    config = BrahmaGatewayConfig(
        enabled=False,
        config_path=tmp_path / "config" / "brahma_connect.json",
        registry_path=tmp_path / "devices.json",
    )
    return BrahmaGateway(tmp_path, config=config)


def test_gateway_admin_routes_require_bearer_token(tmp_path, monkeypatch):
    monkeypatch.delenv("BRAHMA_GATEWAY_ADMIN_TOKEN", raising=False)
    client = TestClient(_gateway(tmp_path).app)

    assert client.get("/health").status_code == 200
    response = client.get("/gateway/devices")
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_gateway_admin_routes_accept_configured_bearer_token(tmp_path, monkeypatch):
    monkeypatch.setenv("BRAHMA_GATEWAY_ADMIN_TOKEN", "test-admin-token")
    client = TestClient(_gateway(tmp_path).app)

    response = client.get(
        "/gateway/devices",
        headers={"Authorization": "Bearer test-admin-token"},
    )
    assert response.status_code == 200
    assert response.json()["ok"] is True


def test_gateway_admin_routes_reject_wrong_bearer_token(tmp_path, monkeypatch):
    monkeypatch.setenv("BRAHMA_GATEWAY_ADMIN_TOKEN", "correct-token")
    client = TestClient(_gateway(tmp_path).app)

    response = client.get(
        "/gateway/logs",
        headers={"Authorization": "Bearer wrong-token"},
    )
    assert response.status_code == 401


def test_websocket_legacy_hello_cannot_auto_pair(tmp_path):
    client = TestClient(_gateway(tmp_path).app)

    with client.websocket_connect("/ws") as websocket:
        websocket.send_json({
            "type": "hello",
            "request_id": "legacy-hello",
            "timestamp": "2026-12-05T00:00:00Z",
            "payload": {"name": "Untrusted Device", "platform": "android"},
        })
        response = websocket.receive_json()

    assert response["type"] == "error"
    assert "Unauthenticated HELLO is disabled" in response["payload"]["error"]
