"""Read-only aggregation helpers used by the dashboard."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from core.storage import Storage


class Statistics:
    """Thin wrapper around ``Storage`` queries for dashboard reporting."""

    def __init__(self, storage: Storage) -> None:
        self.storage = storage

    @staticmethod
    def _today_start() -> str:
        now = datetime.now(timezone.utc)
        return now.replace(hour=0, minute=0, second=0, microsecond=0).isoformat(
            timespec="seconds"
        )

    def dashboard_summary(self) -> dict[str, object]:
        since = self._today_start()
        return {
            "enabled_devices": self.storage.count_enabled_devices(),
            "events_today": self.storage.count_events_since(since),
            "unique_domains_today": self.storage.count_unique_domains_since(since),
        }

    def recent_events(self, limit: int = 25) -> list[dict[str, object]]:
        return self.storage.list_events(limit=limit)

    def top_domains(self, limit: int = 10, device_id: int | None = None):
        return self.storage.top_domains(limit=limit, device_id=device_id)

    def device_activity(self):
        return self.storage.device_activity_counts()

    def hourly_counts(self, hours: int = 24) -> list[dict[str, object]]:
        now = datetime.now(timezone.utc)
        since = (now - timedelta(hours=hours)).isoformat(timespec="seconds")
        until = now.isoformat(timespec="seconds")
        return self.storage.hourly_event_counts(since, until)
