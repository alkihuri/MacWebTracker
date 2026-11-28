"""Command-line entry point for Phase 1 setup and device management."""

import argparse
import logging
import sqlite3
from pathlib import Path

from core.device_manager import DeviceManager
from core.logging_config import configure_logging
from core.storage import Storage


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Mac Web Tracker foundation")
    parser.add_argument(
        "--database",
        default="data/tracker.db",
        help="SQLite database path (default: data/tracker.db)",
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
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    logger = configure_logging()
    try:
        storage = Storage(Path(args.database))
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
        else:
            print(f"Database initialized at {Path(args.database)}")
        return 0
    except (ValueError, sqlite3.Error) as error:
        logger.error("Command failed: %s", type(error).__name__)
        parser.error(str(error))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
