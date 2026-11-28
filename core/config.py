"""Minimal YAML configuration loading for Mac Web Tracker."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass
class AppConfig:
    listen_ip: str
    dns_port: int
    trusted_subnet: str | None
    upstream_host: str
    upstream_port: int
    dns_timeout: float
    max_concurrent_requests: int
    cache_enabled: bool
    cache_ttl: int
    cache_size: int
    database: str
    csv_directory: str
    raw_retention_days: int
    stats_retention_days: int
    log_directory: str
    dashboard_host: str
    dashboard_port: int


_DEFAULTS: dict = {
    "network": {
        "listen_ip": "127.0.0.1",
        "dns_port": 53,
        "subnet": None,
    },
    "dns": {
        "upstream": "1.1.1.1",
        "upstream_port": 53,
        "timeout": 4,
        "max_concurrent_requests": 50,
        "cache_enabled": True,
        "cache_ttl": 60,
        "cache_size": 512,
    },
    "storage": {
        "database": "data/tracker.db",
        "csv_directory": "data/exports",
        "raw_retention_days": 7,
        "stats_retention_days": 90,
    },
    "logging": {
        "directory": "logs",
    },
    "dashboard": {
        "host": "127.0.0.1",
        "port": 5000,
    },
}


def _merge(base: dict, override: dict) -> dict:
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def load_config(path: str | Path = "config.yaml") -> AppConfig:
    """Load ``config.yaml``, applying safe defaults for any missing keys."""
    config_path = Path(path)
    data: dict = {}
    if config_path.exists():
        loaded = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            data = loaded

    merged = _merge(_DEFAULTS, data)
    network = merged["network"]
    dns = merged["dns"]

    return AppConfig(
        listen_ip=str(network["listen_ip"]),
        dns_port=int(network["dns_port"]),
        trusted_subnet=network.get("subnet") or None,
        upstream_host=str(dns["upstream"]),
        upstream_port=int(dns["upstream_port"]),
        dns_timeout=float(dns["timeout"]),
        max_concurrent_requests=int(dns["max_concurrent_requests"]),
        cache_enabled=bool(dns["cache_enabled"]),
        cache_ttl=int(dns["cache_ttl"]),
        cache_size=int(dns["cache_size"]),
        database=str(merged["storage"]["database"]),
        csv_directory=str(merged["storage"]["csv_directory"]),
        raw_retention_days=int(merged["storage"]["raw_retention_days"]),
        stats_retention_days=int(merged["storage"]["stats_retention_days"]),
        log_directory=str(merged["logging"]["directory"]),
        dashboard_host=str(merged["dashboard"]["host"]),
        dashboard_port=int(merged["dashboard"]["port"]),
    )
