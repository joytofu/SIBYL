import yaml
from pathlib import Path

REQUIRED_KEYS = ["execution", "kelly", "exit", "arb", "source_weights", "polling"]


class ConfigError(Exception):
    pass


def load_config(path: str) -> dict:
    p = Path(path)
    if not p.exists():
        raise ConfigError(f"Config file not found: {path}")
    with p.open() as f:
        cfg = yaml.safe_load(f)
    for key in REQUIRED_KEYS:
        if key not in cfg:
            raise ConfigError(f"Missing required config key: '{key}'")
    return cfg
