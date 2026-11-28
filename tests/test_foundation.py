import sqlite3
import tempfile
import unittest
from pathlib import Path

from core.device_manager import DeviceManager
from core.event_processor import EventProcessor, normalize_domain
from core.storage import Storage


class FoundationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.storage = Storage(Path(self.temp_dir.name) / "tracker.db")
        self.devices = DeviceManager(self.storage)
        self.processor = EventProcessor(self.storage)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_device_is_not_monitored_until_explicitly_enabled(self) -> None:
        device_id = self.devices.register("Phone", "aa-bb-cc-dd-ee-ff", "192.168.1.5")

        self.assertIsNone(
            self.processor.process("192.168.1.5", "example.com.", "A", "success")
        )
        self.devices.enable(device_id)
        self.assertIsNotNone(
            self.processor.process("192.168.1.5", "Example.COM.", "a", "success")
        )
        self.assertEqual(self.storage.list_devices()[0]["mac"], "AA:BB:CC:DD:EE:FF")

    def test_unknown_disabled_and_local_clients_are_not_recorded(self) -> None:
        device_id = self.devices.register("Phone", "AA:BB:CC:DD:EE:FF", "192.168.1.5")

        self.assertIsNone(
            self.processor.process("192.168.1.99", "example.com", "A", "success")
        )
        self.devices.enable(device_id)
        self.assertIsNone(
            self.processor.process("192.168.1.5", "printer.local", "A", "success")
        )
        self.assertIsNone(
            self.processor.process("192.168.1.5", "example..com", "A", "success")
        )

    def test_events_are_aggregated_without_storing_payload(self) -> None:
        device_id = self.devices.register(
            "Phone", "AA:BB:CC:DD:EE:FF", "192.168.1.5", enabled=True
        )
        self.processor.process("192.168.1.5", "example.com", "TXT", "success")
        self.processor.process("192.168.1.5", "example.com.", "TXT", "success")

        with self.storage._connect() as connection:
            events = connection.execute(
                "SELECT domain, query_type, response_status FROM dns_events"
            ).fetchall()
            stat = connection.execute(
                "SELECT request_count FROM domain_stats WHERE device_id = ?",
                (device_id,),
            ).fetchone()

        self.assertEqual(len(events), 2)
        self.assertEqual(tuple(events[0]), ("example.com", "TXT", "success"))
        self.assertEqual(stat["request_count"], 2)

    def test_domain_normalization_and_invalid_device_data(self) -> None:
        self.assertEqual(normalize_domain("BÜCHER.example."), "xn--bcher-kva.example")
        with self.assertRaises(ValueError):
            self.devices.register("Bad", "not-a-mac", "192.168.1.2")
        with self.assertRaises(ValueError):
            self.devices.register("Bad", "AA:BB:CC:DD:EE:FF", "not-an-ip")

    def test_device_ip_cannot_be_ambiguous(self) -> None:
        self.devices.register("Phone", "AA:BB:CC:DD:EE:FF", "192.168.1.5")
        with self.assertRaises(sqlite3.IntegrityError):
            self.devices.register("Tablet", "11:22:33:44:55:66", "192.168.1.5")


if __name__ == "__main__":
    unittest.main()
