"""SQLite persistence for device allowlists and DNS metadata."""

import ipaddress
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Storage:
    """A small SQLite store using short-lived, thread-independent connections."""

    def __init__(self, database: str | Path) -> None:
        self.database = Path(database)
        self.database.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 10000")
        return connection

    def initialize(self) -> None:
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS devices (
                    id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    mac TEXT NOT NULL UNIQUE,
                    current_ip TEXT,
                    enabled INTEGER NOT NULL DEFAULT 0 CHECK (enabled IN (0, 1)),
                    description TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    last_seen TEXT
                );
                CREATE TABLE IF NOT EXISTS dns_events (
                    id INTEGER PRIMARY KEY,
                    timestamp TEXT NOT NULL,
                    device_id INTEGER NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
                    client_ip TEXT NOT NULL,
                    domain TEXT NOT NULL,
                    query_type TEXT NOT NULL,
                    response_status TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS domain_stats (
                    id INTEGER PRIMARY KEY,
                    device_id INTEGER NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
                    domain TEXT NOT NULL,
                    request_count INTEGER NOT NULL,
                    first_seen TEXT NOT NULL,
                    last_seen TEXT NOT NULL,
                    UNIQUE (device_id, domain)
                );
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_dns_events_timestamp
                    ON dns_events(timestamp);
                CREATE INDEX IF NOT EXISTS idx_dns_events_device
                    ON dns_events(device_id);
                CREATE INDEX IF NOT EXISTS idx_dns_events_domain
                    ON dns_events(domain);
                CREATE UNIQUE INDEX IF NOT EXISTS idx_devices_current_ip
                    ON devices(current_ip) WHERE current_ip IS NOT NULL;
                CREATE INDEX IF NOT EXISTS idx_domain_stats_device
                    ON domain_stats(device_id);
                CREATE INDEX IF NOT EXISTS idx_domain_stats_domain
                    ON domain_stats(domain);
                """
            )

    @staticmethod
    def _normalize_mac(mac: str) -> str:
        normalized = mac.strip().replace("-", ":").upper()
        parts = normalized.split(":")
        if len(parts) != 6 or any(
            len(part) != 2 or any(char not in "0123456789ABCDEF" for char in part)
            for part in parts
        ):
            raise ValueError("invalid MAC address")
        return normalized

    @staticmethod
    def _normalize_ip(ip: str | None) -> str | None:
        if ip is None or not ip.strip():
            return None
        return str(ipaddress.ip_address(ip.strip()))

    def add_device(
        self,
        name: str,
        mac: str,
        current_ip: str | None = None,
        *,
        enabled: bool = False,
        description: str = "",
    ) -> int:
        if not name.strip():
            raise ValueError("device name is required")
        now = _utc_now()
        with self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO devices
                    (name, mac, current_ip, enabled, description, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    name.strip(),
                    self._normalize_mac(mac),
                    self._normalize_ip(current_ip),
                    int(enabled),
                    description.strip(),
                    now,
                ),
            )
            return int(cursor.lastrowid)

    def list_devices(self) -> list[dict[str, object]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM devices ORDER BY name, id"
            ).fetchall()
            return [dict(row) for row in rows]

    def set_device_enabled(self, device_id: int, enabled: bool) -> bool:
        with self._connect() as connection:
            cursor = connection.execute(
                "UPDATE devices SET enabled = ? WHERE id = ?",
                (int(enabled), device_id),
            )
            return cursor.rowcount == 1

    def update_device_ip(self, device_id: int, current_ip: str | None) -> bool:
        normalized_ip = self._normalize_ip(current_ip)
        with self._connect() as connection:
            cursor = connection.execute(
                "UPDATE devices SET current_ip = ? WHERE id = ?",
                (normalized_ip, device_id),
            )
            return cursor.rowcount == 1

    def delete_device(self, device_id: int) -> bool:
        with self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM devices WHERE id = ?", (device_id,)
            )
            return cursor.rowcount == 1

    def record_event(
        self,
        client_ip: str,
        domain: str,
        query_type: str,
        response_status: str,
    ) -> int | None:
        timestamp = _utc_now()
        with self._connect() as connection:
            device = connection.execute(
                """
                SELECT id FROM devices
                WHERE current_ip = ? AND enabled = 1
                """,
                (client_ip,),
            ).fetchone()
            if device is None:
                return None

            device_id = int(device["id"])
            cursor = connection.execute(
                """
                INSERT INTO dns_events
                    (timestamp, device_id, client_ip, domain, query_type, response_status)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    timestamp,
                    device_id,
                    client_ip,
                    domain,
                    query_type,
                    response_status,
                ),
            )
            connection.execute(
                "UPDATE devices SET last_seen = ? WHERE id = ?",
                (timestamp, device_id),
            )
            connection.execute(
                """
                INSERT INTO domain_stats
                    (device_id, domain, request_count, first_seen, last_seen)
                VALUES (?, ?, 1, ?, ?)
                ON CONFLICT(device_id, domain) DO UPDATE SET
                    request_count = request_count + 1,
                    last_seen = excluded.last_seen
                """,
                (device_id, domain, timestamp, timestamp),
            )
            return int(cursor.lastrowid)

    def cleanup_events(self, retention_days: int = 7) -> int:
        if retention_days < 1:
            raise ValueError("retention_days must be positive")
        cutoff_time = self._cutoff_timestamp(retention_days)
        with self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM dns_events WHERE timestamp < ?", (cutoff_time,)
            )
            return cursor.rowcount

    def cleanup_domain_stats(self, retention_days: int = 90) -> int:
        if retention_days < 1:
            raise ValueError("retention_days must be positive")
        cutoff_time = self._cutoff_timestamp(retention_days)
        with self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM domain_stats WHERE last_seen < ?", (cutoff_time,)
            )
            return cursor.rowcount

    @staticmethod
    def _cutoff_timestamp(retention_days: int) -> str:
        cutoff = datetime.now(timezone.utc).timestamp() - retention_days * 86400
        return datetime.fromtimestamp(cutoff, timezone.utc).isoformat(
            timespec="seconds"
        )

    def get_device_by_mac(self, mac: str) -> dict[str, object] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM devices WHERE mac = ?", (self._normalize_mac(mac),)
            ).fetchone()
            return dict(row) if row is not None else None

    def get_setting(self, key: str, default: str | None = None) -> str | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT value FROM settings WHERE key = ?", (key,)
            ).fetchone()
            return row["value"] if row is not None else default

    def set_setting(self, key: str, value: str) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO settings (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, value),
            )

    def delete_setting(self, key: str) -> None:
        with self._connect() as connection:
            connection.execute("DELETE FROM settings WHERE key = ?", (key,))

    def list_events(
        self,
        *,
        device_id: int | None = None,
        domain: str | None = None,
        since: str | None = None,
        until: str | None = None,
        limit: int | None = None,
    ) -> list[dict[str, object]]:
        query = [
            """
            SELECT dns_events.id, dns_events.timestamp, dns_events.client_ip,
                   dns_events.domain, dns_events.query_type,
                   dns_events.response_status, devices.name AS device_name,
                   devices.mac AS device_mac
            FROM dns_events
            JOIN devices ON devices.id = dns_events.device_id
            WHERE 1 = 1
            """
        ]
        params: list[object] = []
        if device_id is not None:
            query.append("AND dns_events.device_id = ?")
            params.append(device_id)
        if domain is not None:
            query.append("AND dns_events.domain = ?")
            params.append(domain)
        if since is not None:
            query.append("AND dns_events.timestamp >= ?")
            params.append(since)
        if until is not None:
            query.append("AND dns_events.timestamp < ?")
            params.append(until)
        query.append("ORDER BY dns_events.timestamp DESC")
        if limit is not None:
            query.append("LIMIT ?")
            params.append(limit)

        with self._connect() as connection:
            rows = connection.execute(" ".join(query), params).fetchall()
            return [dict(row) for row in rows]

    def count_events_since(self, since: str) -> int:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS n FROM dns_events WHERE timestamp >= ?",
                (since,),
            ).fetchone()
            return int(row["n"])

    def count_unique_domains_since(self, since: str) -> int:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT COUNT(DISTINCT domain) AS n FROM dns_events "
                "WHERE timestamp >= ?",
                (since,),
            ).fetchone()
            return int(row["n"])

    def count_enabled_devices(self) -> int:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS n FROM devices WHERE enabled = 1"
            ).fetchone()
            return int(row["n"])

    def hourly_event_counts(self, since: str, until: str) -> list[dict[str, object]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT substr(timestamp, 1, 13) AS hour, COUNT(*) AS count
                FROM dns_events
                WHERE timestamp >= ? AND timestamp < ?
                GROUP BY hour
                ORDER BY hour
                """,
                (since, until),
            ).fetchall()
            return [dict(row) for row in rows]

    def top_domains(
        self, *, limit: int = 10, device_id: int | None = None
    ) -> list[dict[str, object]]:
        query = [
            "SELECT domain, SUM(request_count) AS requests, "
            "MIN(first_seen) AS first_seen, MAX(last_seen) AS last_seen "
            "FROM domain_stats WHERE 1 = 1"
        ]
        params: list[object] = []
        if device_id is not None:
            query.append("AND device_id = ?")
            params.append(device_id)
        query.append("GROUP BY domain ORDER BY requests DESC LIMIT ?")
        params.append(limit)
        with self._connect() as connection:
            rows = connection.execute(" ".join(query), params).fetchall()
            return [dict(row) for row in rows]

    def device_activity_counts(self) -> list[dict[str, object]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT devices.id, devices.name, COUNT(dns_events.id) AS requests
                FROM devices
                LEFT JOIN dns_events ON dns_events.device_id = devices.id
                GROUP BY devices.id
                ORDER BY requests DESC
                """
            ).fetchall()
            return [dict(row) for row in rows]
