"""Tests for CSV export, retention cleanup, and dashboard statistics."""

from __future__ import annotations

import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from core.csv_exporter import CsvExporter
from core.device_manager import DeviceManager
from core.retention import RetentionPolicy
from core.statistics import Statistics
from core.storage import Storage


class _StorageTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.storage = Storage(Path(self.temp_dir.name) / "tracker.db")
        self.devices = DeviceManager(self.storage)
        self.device_id = self.devices.register(
            "Test Phone", "AA:BB:CC:11:22:33", "192.168.15.30", enabled=True
        )
        self.storage.record_event(
            client_ip="192.168.15.30",
            domain="youtube.com",
            query_type="A",
            response_status="success",
        )
        self.storage.record_event(
            client_ip="192.168.15.30",
            domain="github.com",
            query_type="A",
            response_status="success",
        )


class CsvExporterTests(_StorageTestCase):
    def test_export_all_contains_recorded_events(self) -> None:
        export_dir = Path(self.temp_dir.name) / "exports"
        exporter = CsvExporter(self.storage, export_dir)
        path = exporter.export_all()
        content = path.read_text(encoding="utf-8-sig")
        self.assertIn("timestamp,device_name,mac,ip,domain,query_type,status", content)
        self.assertIn("youtube.com", content)
        self.assertIn("github.com", content)
        self.assertIn("AA:BB:CC:11:22:33", content)

    def test_export_day_and_device_and_domain(self) -> None:
        export_dir = Path(self.temp_dir.name) / "exports"
        exporter = CsvExporter(self.storage, export_dir)
        day_path = exporter.export_day(date.today())
        self.assertTrue(day_path.exists())
        device_path = exporter.export_device(self.device_id)
        self.assertIn("youtube.com", device_path.read_text(encoding="utf-8-sig"))
        domain_path = exporter.export_domain("youtube.com")
        domain_content = domain_path.read_text(encoding="utf-8-sig")
        self.assertIn("youtube.com", domain_content)
        self.assertNotIn("github.com", domain_content)


class RetentionPolicyTests(_StorageTestCase):
    def test_run_removes_only_data_past_retention_window(self) -> None:
        old_timestamp = (
            datetime.now(timezone.utc) - timedelta(days=30)
        ).isoformat(timespec="seconds")
        with self.storage._connect() as connection:
            connection.execute(
                "UPDATE dns_events SET timestamp = ?", (old_timestamp,)
            )
            connection.execute(
                "UPDATE domain_stats SET last_seen = ?", (old_timestamp,)
            )

        policy = RetentionPolicy(
            self.storage, raw_retention_days=7, stats_retention_days=120
        )
        result = policy.run()
        self.assertEqual(result["dns_events_removed"], 2)
        self.assertEqual(result["domain_stats_removed"], 0)


class StatisticsTests(_StorageTestCase):
    def test_dashboard_summary_counts_todays_activity(self) -> None:
        statistics = Statistics(self.storage)
        summary = statistics.dashboard_summary()
        self.assertEqual(summary["enabled_devices"], 1)
        self.assertEqual(summary["events_today"], 2)
        self.assertEqual(summary["unique_domains_today"], 2)

    def test_top_domains_and_device_activity(self) -> None:
        statistics = Statistics(self.storage)
        top = statistics.top_domains()
        self.assertEqual({row["domain"] for row in top}, {"youtube.com", "github.com"})
        activity = statistics.device_activity()
        self.assertEqual(activity[0]["requests"], 2)


if __name__ == "__main__":
    unittest.main()
