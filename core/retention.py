"""Scheduled cleanup of raw events and aggregated statistics by age."""

from __future__ import annotations

import logging

from core.storage import Storage

logger = logging.getLogger("mac_web_tracker")


class RetentionPolicy:
    """Applies configurable raw/aggregated retention windows to storage."""

    def __init__(
        self,
        storage: Storage,
        *,
        raw_retention_days: int = 7,
        stats_retention_days: int = 90,
    ) -> None:
        self.storage = storage
        self.raw_retention_days = raw_retention_days
        self.stats_retention_days = stats_retention_days

    def run(self) -> dict[str, int]:
        removed_events = self.storage.cleanup_events(self.raw_retention_days)
        removed_stats = self.storage.cleanup_domain_stats(self.stats_retention_days)
        logger.info("Database cleanup completed")
        return {"dns_events_removed": removed_events, "domain_stats_removed": removed_stats}
