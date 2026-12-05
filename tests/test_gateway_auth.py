from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
import pytest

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


def test_pairing_offer_is_single_use(tmp_path):
    gateway = _gateway(tmp_path)
    offer = gateway.create_pairing_offer()
    client = TestClient(gateway.app)

    with client.websocket_connect("/ws") as websocket:
        websocket.send_json({
            "type": "pair_request",
            "request_id": "first-pair",
            "timestamp": "2026-12-05T00:00:00Z",
            "payload": {
                "pairing_code": offer["pairing_code"],
                "device_name": "Browser Companion",
                "platform": "mobile",
            },
        })
        first = websocket.receive_json()
        assert first["type"] == "pair_approved"
        assert first["payload"]["success"] is True

        websocket.send_json({
            "type": "pair_request",
            "request_id": "replay-pair",
            "timestamp": "2026-12-05T00:00:01Z",
            "payload": {
                "pairing_code": offer["pairing_code"],
                "device_name": "Attacker Replay",
                "platform": "mobile",
            },
        })
        second = websocket.receive_json()
        assert second["type"] == "error"
        assert second["payload"]["success"] is False

    assert len(gateway.device_manager.list_devices()) == 1


def test_pairing_code_attempts_are_rate_limited_per_ip(tmp_path):
    client = TestClient(_gateway(tmp_path).app)

    with client.websocket_connect("/ws") as websocket:
        for index in range(5):
            websocket.send_json({
                "type": "pair_request",
                "request_id": f"bad-pair-{index}",
                "timestamp": "2026-12-05T00:00:00Z",
                "payload": {"pairing_code": "000000"},
            })
            response = websocket.receive_json()
            assert response["type"] == "error"
            assert "Invalid or expired" in response["payload"]["error"]

        websocket.send_json({
            "type": "pair_request",
            "request_id": "rate-limited-pair",
            "timestamp": "2026-12-05T00:00:01Z",
            "payload": {"pairing_code": "000000"},
        })
        limited = websocket.receive_json()

    assert limited["type"] == "error"
    assert "Too many invalid pairing attempts" in limited["payload"]["error"]



def test_websocket_rejects_untrusted_browser_origin(tmp_path):
    client = TestClient(_gateway(tmp_path).app)

    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect(
            "/ws",
            headers={"origin": "https://attacker.example"},
        ):
            pass

    assert exc.value.code == 1008


def test_websocket_accepts_same_origin_browser_client(tmp_path):
    client = TestClient(_gateway(tmp_path).app)

    with client.websocket_connect(
        "/ws",
        headers={"origin": "http://testserver"},
    ) as websocket:
        websocket.send_json({
            "type": "ping",
            "request_id": "same-origin-ping",
            "timestamp": "2026-12-05T00:00:00Z",
            "payload": {},
        })
        assert websocket.receive_json()["type"] == "pong"


def test_websocket_message_size_is_limited(tmp_path, monkeypatch):
    monkeypatch.setenv("BRAHMA_GATEWAY_MAX_WS_MESSAGE_BYTES", "1024")
    client = TestClient(_gateway(tmp_path).app)

    with client.websocket_connect("/ws") as websocket:
        websocket.send_json({
            "type": "ping",
            "request_id": "oversized-message",
            "timestamp": "2026-12-05T00:00:00Z",
            "payload": {"data": "x" * 2048},
        })
        with pytest.raises(WebSocketDisconnect) as exc:
            websocket.receive_json()

    assert exc.value.code == 1009


def test_websocket_connection_limit_is_enforced(tmp_path, monkeypatch):
    monkeypatch.setenv("BRAHMA_GATEWAY_MAX_WS_CONNECTIONS", "1")
    client = TestClient(_gateway(tmp_path).app)

    with client.websocket_connect("/ws"):
        with pytest.raises(WebSocketDisconnect) as exc:
            with client.websocket_connect("/ws"):
                pass

    assert exc.value.code == 1013


def test_websocket_explicit_origin_allowlist(tmp_path, monkeypatch):
    monkeypatch.setenv(
        "BRAHMA_GATEWAY_ALLOWED_WS_ORIGINS",
        "https://companion.example",
    )
    client = TestClient(_gateway(tmp_path).app)

    with client.websocket_connect(
        "/ws",
        headers={"origin": "https://companion.example"},
    ) as websocket:
        websocket.send_json({
            "type": "ping",
            "request_id": "allowlisted-origin-ping",
            "timestamp": "2026-12-05T00:00:00Z",
            "payload": {},
        })
        assert websocket.receive_json()["type"] == "pong"
