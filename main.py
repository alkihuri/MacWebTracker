"""Command-line entry point for device management and the DNS engine."""

import argparse
import getpass
import signal
import sqlite3
import threading
from datetime import date
from pathlib import Path

from core.config import load_config
from core.csv_exporter import CsvExporter
from core.device_manager import DeviceManager
from core.dns_cache import DnsCache
from core.dns_forwarder import DnsForwarder
from core.dns_server import DnsServer, DnsServerConfig
from core.event_processor import EventProcessor
from core.logging_config import configure_logging
from core.network_discovery import NetworkDiscovery
from core.retention import RetentionPolicy
from core.storage import Storage


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Mac Web Tracker")
    parser.add_argument(
        "--database",
        default=None,
        help="SQLite database path (default: from config.yaml)",
    )
    parser.add_argument(
        "--config",
        default="config.yaml",
        help="configuration file path (default: config.yaml)",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init-db", help="initialize the local SQLite database")

    add_device = commands.add_parser("add-device", help="register a device")
    add_device.add_argument("name")
    add_device.add_argument("mac")
    add_device.add_argument("--ip")
    add_device.add_argument("--description", default="")

    commands.add_parser("list-devices", help="list registered devices")
    enable = commands.add_parser("enable", help="enable monitoring for a device")
    enable.add_argument("device_id", type=int)
    disable = commands.add_parser("disable", help="disable monitoring for a device")
    disable.add_argument("device_id", type=int)
    commands.add_parser(
        "serve-dns", help="run the DNS forwarder/server until interrupted"
    )
    commands.add_parser(
        "discover-devices",
        help="refresh registered devices' IPs from the OS ARP cache",
    )
    commands.add_parser(
        "set-dashboard-password",
        help="set (or change) the dashboard login password",
    )
    export_csv = commands.add_parser(
        "export-csv", help="export recorded DNS events as CSV"
    )
    export_csv.add_argument(
        "scope", choices=["today", "week", "device", "domain", "all"]
    )
    export_csv.add_argument("--device-id", type=int)
    export_csv.add_argument("--domain")
    commands.add_parser(
        "cleanup", help="apply raw/aggregated data retention policies now"
    )
    commands.add_parser(
        "serve-dashboard", help="run the Flask dashboard until interrupted"
    )
    return parser


def _run_dns_server(config_path: str, database: str | None) -> int:
    app_config = load_config(config_path)
    logger = configure_logging(app_config.log_directory)
    storage = Storage(Path(database or app_config.database))
    event_processor = EventProcessor(storage)

    cache = (
        DnsCache(maxsize=app_config.cache_size, ttl=app_config.cache_ttl)
        if app_config.cache_enabled
        else None
    )
    forwarder = DnsForwarder(
        app_config.upstream_host,
        app_config.upstream_port,
        timeout=app_config.dns_timeout,
        cache=cache,
    )
    server_config = DnsServerConfig(
        listen_ip=app_config.listen_ip,
        listen_port=app_config.dns_port,
        trusted_subnet=app_config.trusted_subnet,
        max_concurrent_requests=app_config.max_concurrent_requests,
        query_timeout=app_config.dns_timeout,
    )
    server = DnsServer(server_config, forwarder, event_processor)

    stop_event = threading.Event()

    def _handle_signal(signum: int, _frame: object) -> None:
        logger.info("Shutdown signal received")
        stop_event.set()

    signal.signal(signal.SIGINT, _handle_signal)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle_signal)

    server.start()
    print(
        f"DNS server listening on {app_config.listen_ip}:{app_config.dns_port}, "
        f"forwarding to {app_config.upstream_host}:{app_config.upstream_port}. "
        "Press Ctrl+C to stop."
    )
    try:
        while not stop_event.wait(timeout=0.5):
            pass
    finally:
        server.stop()
    return 0


def _run_dashboard(config_path: str, database: str | None) -> int:
    app_config = load_config(config_path)
    configure_logging(app_config.log_directory)
    storage = Storage(Path(database or app_config.database))
    from dashboard.app import create_app

    app = create_app(app_config, storage=storage)
    print(
        f"Dashboard listening on http://{app_config.dashboard_host}:"
        f"{app_config.dashboard_port}. Press Ctrl+C to stop."
    )
    app.run(host=app_config.dashboard_host, port=app_config.dashboard_port)
    return 0


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    if args.command == "serve-dns":
        try:
            return _run_dns_server(args.config, args.database)
        except ValueError as error:
            parser.error(str(error))
            return 2

    if args.command == "serve-dashboard":
        return _run_dashboard(args.config, args.database)

    logger = configure_logging()
    try:
        app_config = load_config(args.config)
        database = args.database or app_config.database
        storage = Storage(Path(database))
        devices = DeviceManager(storage)
        if args.command == "add-device":
            device_id = devices.register(
                args.name, args.mac, args.ip, description=args.description
            )
            print(f"Registered device {device_id}; monitoring is disabled by default.")
            logger.info("Device registered")
        elif args.command == "list-devices":
            for device in devices.devices():
                state = "enabled" if device["enabled"] else "disabled"
                print(
                    f'{device["id"]}: {device["name"]} '
                    f'({device["mac"]}, {device["current_ip"] or "no IP"}) {state}'
                )
        elif args.command in ("enable", "disable"):
            enabled = args.command == "enable"
            if not devices.enable(args.device_id, enabled):
                parser.error(f"device {args.device_id} does not exist")
            print(f"Monitoring {'enabled' if enabled else 'disabled'}.")
        elif args.command == "discover-devices":
            discovery = NetworkDiscovery(devices)
            updated = discovery.refresh_known_devices()
            if not updated:
                print("No registered device IPs changed.")
            for change in updated:
                print(
                    f'{change["name"]} ({change["mac"]}): '
                    f'{change["previous_ip"]} -> {change["current_ip"]}'
                )
        elif args.command == "set-dashboard-password":
            from dashboard.auth import set_dashboard_password

            password = getpass.getpass("New dashboard password: ")
            confirm = getpass.getpass("Confirm password: ")
            if password != confirm:
                parser.error("passwords do not match")
            set_dashboard_password(storage, password)
            print("Dashboard password updated.")
        elif args.command == "export-csv":
            exporter = CsvExporter(storage, app_config.csv_directory)
            if args.scope == "today":
                path = exporter.export_day(date.today())
            elif args.scope == "week":
                path = exporter.export_week(date.today())
            elif args.scope == "device":
                if args.device_id is None:
                    parser.error("--device-id is required for scope 'device'")
                path = exporter.export_device(args.device_id)
            elif args.scope == "domain":
                if not args.domain:
                    parser.error("--domain is required for scope 'domain'")
                path = exporter.export_domain(args.domain)
            else:
                path = exporter.export_all()
            print(f"Exported CSV to {path}")
        elif args.command == "cleanup":
            retention = RetentionPolicy(
                storage,
                raw_retention_days=app_config.raw_retention_days,
                stats_retention_days=app_config.stats_retention_days,
            )
            result = retention.run()
            print(
                f"Removed {result['dns_events_removed']} raw events and "
                f"{result['domain_stats_removed']} stale domain stats."
            )
        else:
            print(f"Database initialized at {Path(database)}")
        return 0
    except (ValueError, sqlite3.Error) as error:
        logger.error("Command failed: %s", type(error).__name__)
        parser.error(str(error))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
