"""CSV export of recorded DNS metadata events.

Only the fields already stored by ``core.storage`` are exported: no packet
payloads, no raw DNS wire data, and nothing beyond domain/device metadata.
"""

from __future__ import annotations

import csv
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from core.storage import Storage

_HEADER = ["timestamp", "device_name", "mac", "ip", "domain", "query_type", "status"]


def _day_bounds(day: date) -> tuple[str, str]:
    start = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
    end = start + timedelta(days=1)
    return start.isoformat(timespec="seconds"), end.isoformat(timespec="seconds")


class CsvExporter:
    """Writes Excel-compatible CSV exports to ``csv_directory``."""

    def __init__(self, storage: Storage, csv_directory: str | Path = "data/exports") -> None:
        self.storage = storage
        self.csv_directory = Path(csv_directory).resolve()
        self.csv_directory.mkdir(parents=True, exist_ok=True)

    def _write(self, filename: str, rows: list[dict[str, object]]) -> Path:
        path = self.csv_directory / filename
        with path.open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            writer.writerow(_HEADER)
            for row in rows:
                timestamp = str(row["timestamp"]).replace("T", " ")
                writer.writerow(
                    [
                        timestamp,
                        row["device_name"],
                        row["device_mac"],
                        row["client_ip"],
                        row["domain"],
                        row["query_type"],
                        row["response_status"],
                    ]
                )
        return path

    def export(
        self,
        *,
        since: str | None = None,
        until: str | None = None,
        device_id: int | None = None,
        domain: str | None = None,
        filename: str | None = None,
    ) -> Path:
        rows = self.storage.list_events(
            device_id=device_id, domain=domain, since=since, until=until
        )
        name = filename or f"export-{datetime.now(timezone.utc):%Y%m%dT%H%M%S}.csv"
        return self._write(name, rows)

    def export_day(self, day: date) -> Path:
        since, until = _day_bounds(day)
        return self.export(since=since, until=until, filename=f"{day.isoformat()}.csv")

    def export_week(self, end_day: date) -> Path:
        start_day = end_day - timedelta(days=6)
        since, _ = _day_bounds(start_day)
        _, until = _day_bounds(end_day)
        filename = f"week-{start_day.isoformat()}-to-{end_day.isoformat()}.csv"
        return self.export(since=since, until=until, filename=filename)

    def export_device(self, device_id: int) -> Path:
        return self.export(device_id=device_id, filename=f"device-{device_id}.csv")

    def export_domain(self, domain: str) -> Path:
        safe_name = "".join(ch if ch.isalnum() or ch in "-." else "_" for ch in domain)
        return self.export(domain=domain, filename=f"domain-{safe_name}.csv")

    def export_all(self) -> Path:
        return self.export(filename="full-log.csv")
