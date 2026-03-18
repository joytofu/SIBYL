import pytest
import yaml
import tempfile
import os
from config_loader import load_config, ConfigError


VALID_CONFIG = {
    "execution": {
        "auto_execute_confidence_threshold": 0.75,
        "auto_execute_max_size_usdc": 50.0,
        "max_single_position_usdc": 200.0,
        "max_total_exposure_usdc": 1000.0,
        "min_edge_threshold": 0.03,
        "approval_timeout_seconds": 120,
    },
    "kelly": {"max_fraction": 0.25},
    "exit": {"profit_threshold": 0.80, "stop_loss_pct": 0.50},
    "arb": {
        "polymarket_fee_rate": 0.02,
        "kalshi_fee_rate": 0.015,
        "manifold_fee_rate": 0.00,
    },
    "source_weights": {
        "manifold": 0.25,
        "kalshi": 0.30,
        "metaculus": 0.25,
        "polymarket_momentum": 0.20,
    },
    "polling": {
        "polymarket_interval_seconds": 15,
        "kalshi_interval_seconds": 30,
        "manifold_interval_seconds": 30,
        "metaculus_interval_seconds": 60,
        "data_ttl_seconds": 120,
    },
}


def write_config(data: dict) -> str:
    f = tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False)
    yaml.dump(data, f)
    f.close()
    return f.name


def test_load_valid_config():
    path = write_config(VALID_CONFIG)
    cfg = load_config(path)
    assert cfg["execution"]["max_single_position_usdc"] == 200.0
    assert cfg["kelly"]["max_fraction"] == 0.25
    os.unlink(path)


def test_missing_required_key_raises():
    bad = {k: v for k, v in VALID_CONFIG.items() if k != "execution"}
    path = write_config(bad)
    with pytest.raises(ConfigError, match="execution"):
        load_config(path)
    os.unlink(path)


def test_file_not_found_raises():
    with pytest.raises(ConfigError, match="not found"):
        load_config("/nonexistent/config.yaml")
