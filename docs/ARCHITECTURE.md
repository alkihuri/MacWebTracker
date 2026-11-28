# Architecture

## Overview

Mac Web Tracker is a local DNS-monitoring MVP for a home network, built as a
small set of independent, testable modules rather than a monolithic script.

```
Windows 10
    |
    v
MAC WEB TRACKER
    |
    +-- core/dns_server.py        UDP/TCP listener, trusted-subnet check
    +-- core/dns_forwarder.py     Upstream forwarding with timeout/cache
    +-- core/dns_cache.py         Bounded in-memory DNS response cache
    +-- core/event_processor.py  Domain normalization, filtering, storage hand-off
    +-- core/device_manager.py   Explicit device allowlist (CRUD)
    +-- core/network_discovery.py ARP-cache based IP refresh for known devices
    +-- core/storage.py           SQLite persistence (WAL mode)
    +-- core/csv_exporter.py      CSV export (Excel-compatible)
    +-- core/statistics.py        Read-only aggregation for the dashboard
    +-- core/retention.py         Raw/aggregated data retention cleanup
    +-- dashboard/                Flask web UI (login required)
```

## Request flow

1. A monitored device sends a DNS query to the netbook's IP on port 53.
2. `core/dns_server.py` accepts the UDP/TCP packet and rejects any source
   outside the configured trusted subnet.
3. `core/event_processor.py` checks whether the client IP belongs to an
   *enabled* device (via `core/storage.py`); unknown or disabled devices'
   queries are forwarded normally but never persisted.
4. The domain name is normalized (IDNA, lowercase, trailing dot stripped,
   local/internal suffixes excluded) and recorded (`dns_events`,
   `domain_stats`), without storing the raw DNS payload.
5. `core/dns_forwarder.py` forwards the original query upstream (default
   `1.1.1.1:53`), using a small LRU/TTL cache to avoid redundant upstream
   traffic, and returns the real DNS answer to the client unchanged.

## Storage

SQLite (`data/tracker.db`, WAL mode) with four tables: `devices`,
`dns_events`, `domain_stats`, `settings`. Indexes exist on
`dns_events(timestamp)`, `dns_events(device_id)`, `dns_events(domain)`, and on
`domain_stats(device_id)`/`domain_stats(domain)`. `core/retention.py` deletes
raw events older than `raw_retention_days` (default 7) and aggregated
statistics older than `stats_retention_days` (default 90).

## Dashboard

`dashboard/app.py` builds a Flask app bound to the same SQLite database.
Session cookies are signed with a secret key persisted in the `settings`
table. The dashboard refuses all access until an administrator runs
`python main.py set-dashboard-password` once; there is no default password.
By default it only listens on `127.0.0.1`; LAN exposure requires explicitly
changing `dashboard.host` in `config.yaml`.

## What this system does not do

- It does not inspect packet payloads, URLs, search terms, or page content.
- It does not store DNS TXT record contents.
- It does not bypass DoH/DoT/VPN/Private Relay/Private DNS.
- It does not auto-register or auto-enable new devices.
- It does not act as an open DNS resolver (trusted-subnet filtering only).
