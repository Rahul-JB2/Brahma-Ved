from pathlib import Path

from brahma_connect.gateway.server import BrahmaGatewayConfig


def test_gateway_is_disabled_and_loopback_only_without_config(tmp_path: Path):
    config = BrahmaGatewayConfig.load(tmp_path)

    assert config.enabled is False
    assert config.host == "127.0.0.1"
    assert config.advertise is False


def test_gateway_explicit_local_config_is_preserved(tmp_path: Path):
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "brahma_connect.json").write_text(
        '{"enabled": true, "host": "127.0.0.1", "advertise": false}',
        encoding="utf-8",
    )

    config = BrahmaGatewayConfig.load(tmp_path)

    assert config.enabled is True
    assert config.host == "127.0.0.1"
    assert config.advertise is False
