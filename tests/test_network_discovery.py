"""Tests for ARP-table parsing and NetworkDiscovery's conservative refresh."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from core.device_manager import DeviceManager
from core.network_discovery import (
    NetworkDiscovery,
    parse_unix_arp_table,
    parse_windows_arp_table,
)
from core.storage import Storage

WINDOWS_ARP_SAMPLE = """
Interface: 192.168.15.10 --- 0x9
  Internet Address      Physical Address      Type
  192.168.15.1           8e-5d-f2-78-6b-01     dynamic
  192.168.15.30          aa-bb-cc-11-22-33     dynamic
  192.168.15.254         ff-ff-ff-ff-ff-ff     static
"""

UNIX_ARP_SAMPLE = """
192.168.15.1 dev eth0 lladdr 8e:5d:f2:78:6b:01 REACHABLE
192.168.15.30 dev eth0 lladdr aa:bb:cc:11:22:33 STALE
"""


class WindowsArpParsingTests(unittest.TestCase):
    def test_parses_mac_to_ip(self) -> None:
        table = parse_windows_arp_table(WINDOWS_ARP_SAMPLE)
        self.assertEqual(table["AA:BB:CC:11:22:33"], "192.168.15.30")
        self.assertEqual(table["8E:5D:F2:78:6B:01"], "192.168.15.1")


class UnixArpParsingTests(unittest.TestCase):
    def test_parses_mac_to_ip(self) -> None:
        table = parse_unix_arp_table(UNIX_ARP_SAMPLE)
        self.assertEqual(table["AA:BB:CC:11:22:33"], "192.168.15.30")


class NetworkDiscoveryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.storage = Storage(Path(self.temp_dir.name) / "tracker.db")
        self.devices = DeviceManager(self.storage)

    def test_updates_known_device_ip_only(self) -> None:
        device_id = self.devices.register("Test Phone", "AA:BB:CC:11:22:33")
        discovery = NetworkDiscovery(
            self.devices,
            command_runner=lambda: {"AA:BB:CC:11:22:33": "192.168.15.99"},
        )
        updated = discovery.refresh_known_devices()
        self.assertEqual(len(updated), 1)
        self.assertEqual(updated[0]["current_ip"], "192.168.15.99")
        devices = {d["id"]: d for d in self.devices.devices()}
        self.assertEqual(devices[device_id]["current_ip"], "192.168.15.99")

    def test_does_not_register_unknown_mac(self) -> None:
        discovery = NetworkDiscovery(
            self.devices,
            command_runner=lambda: {"FF:FF:FF:FF:FF:FF": "192.168.15.200"},
        )
        updated = discovery.refresh_known_devices()
        self.assertEqual(updated, [])
        self.assertEqual(self.devices.devices(), [])

    def test_handles_arp_command_failure(self) -> None:
        def _failing() -> dict[str, str]:
            raise OSError("arp unavailable")

        discovery = NetworkDiscovery(self.devices, command_runner=_failing)
        self.assertEqual(discovery.refresh_known_devices(), [])


if __name__ == "__main__":
    unittest.main()
