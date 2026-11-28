# Mac Web Tracker

Mac Web Tracker is intended to record DNS **domain metadata only** for devices
that have been explicitly registered and enabled by the network owner. A DNS
query is not proof that a person opened or viewed a website. The application
must not capture packet payloads, full URLs, passwords, or page contents.

## Architecture proposal

The Windows 10 MVP is a single local Python process split into small modules:

- A DNS UDP/TCP forwarder receives DNS messages, applies a concurrency limit,
  forwards the original message to a configured upstream resolver, and relays
  the response. It listens only on a trusted LAN address; its default should be
  loopback until the owner configures and explicitly opens LAN access.
- An event processor extracts only the question name/type and response status.
  Client IPs are matched against an explicit device allowlist. Unknown or
  disabled devices are never added automatically.
- A SQLite store uses WAL, parameterized statements, short-lived connections,
  indexes, raw-event retention, and per-device/domain aggregates.
- A loopback-only Flask dashboard can manage devices and inspect events.
  LAN dashboard access, if added, must require authentication.
- CSV export and Windows Task Scheduler scripts are separate deployment
  components. They must not change router or Windows network settings
  automatically.

The router must be configured manually, if it supports advertising a custom DNS
server. First verify the netbook's actual IP/MAC and that the chosen static or
reserved address is unused. Do not use `192.168.15.20` (reserved for another
device). Test DNS redirection with one consented device and keep a fallback DNS
configuration for when the netbook is offline.

DNS-over-HTTPS, DNS-over-TLS, VPNs, Private Relay, Android Private DNS, client
caches, and randomized MAC addresses limit visibility. This project will not
try to bypass these protections. No observed query does not mean no browsing;
an observed query does not confirm a visit.

## Current implementation

All phases of the MVP are implemented:

- **Phase 1 — Foundation**: device allowlisting (`core/device_manager.py`),
  domain validation and event recording (`core/event_processor.py`), SQLite
  persistence in WAL mode (`core/storage.py`), rotating logging
  (`core/logging_config.py`).
- **Phase 2 — DNS engine**: UDP/TCP DNS forwarder (`core/dns_server.py`,
  `core/dns_forwarder.py`) relaying to a configurable upstream resolver, a
  bounded/TTL answer cache (`core/dns_cache.py`), a concurrent-request limit,
  `REFUSED` responses to clients outside the trusted subnet (never an open
  resolver), and recording only for registered, explicitly enabled devices.
- **Phase 3 — Device mapping**: `core/network_discovery.py` reads the OS's own
  ARP cache (`arp -a` on Windows, `ip neigh`/`arp -n` elsewhere) to refresh
  the current IP of *already-registered* devices only; it never scans the
  network and never auto-registers or auto-enables a device.
- **Phase 4 — Dashboard**: a Flask app (`dashboard/`) with dashboard,
  devices, domains, and analytics pages, gated behind a password that must be
  set explicitly (there is no default password) and binds to `127.0.0.1`
  unless reconfigured. CSV export is available from the dashboard and CLI
  (`core/csv_exporter.py`), and retention cleanup
  (`core/retention.py`) removes raw events and aggregated stats past their
  configured retention windows.
- **Phase 5 — Windows deployment**: `scripts/install.bat`,
  `uninstall.bat`, `start.bat`, `stop.bat` register/remove/control Windows
  Task Scheduler entries that auto-start the DNS server and dashboard at
  boot. See `docs/WINDOWS_SETUP.md`.
- **Phase 6 — Integration**: see `docs/NETWORK_SETUP.md` for the manual,
  verify-before-use Netis WF2780 configuration procedure, and the
  "Hardware integration notes" section below for what could and could not
  be exercised in this development environment.

Further reading: `docs/ARCHITECTURE.md`, `docs/NETWORK_SETUP.md`,
`docs/WINDOWS_SETUP.md`, `docs/TROUBLESHOOTING.md`, `docs/PRIVACY.md`.

Python 3.11+ is required. Run the tests from the repository root:

```console
python -m unittest discover -s tests -v
```

### Device management

```console
python main.py init-db
python main.py add-device "Test phone" AA:BB:CC:11:22:33 --ip 192.168.15.30
python main.py list-devices
python main.py enable 1
python main.py discover-devices   # refresh known devices' IPs from the ARP cache
```

Newly registered devices are disabled until explicitly enabled. The CLI writes
rotating operational logs to `logs/system.log`; it does not place DNS names,
device addresses, or packet data in those logs.

### DNS server

Install dependencies and run the DNS forwarder/server using `config.yaml`
(edit `network.listen_ip`, `network.subnet`, and `network.dns_port` before
exposing it beyond loopback; binding port 53 needs administrator/root
privileges):

```console
pip install -r requirements.txt
python main.py --config config.yaml serve-dns
```

Press Ctrl+C for a graceful shutdown. The server only answers clients inside
`network.subnet`; everyone else receives `REFUSED`, so it is never an open
resolver.

### Dashboard

```console
python main.py set-dashboard-password   # required before first use; no default password
python main.py serve-dashboard
```

Then open `http://127.0.0.1:5000`. LAN access requires explicitly changing
`dashboard.host` in `config.yaml`.

### CSV export and retention

```console
python main.py export-csv today
python main.py export-csv week
python main.py export-csv device --device-id 1
python main.py export-csv domain --domain youtube.com
python main.py export-csv all
python main.py cleanup   # applies raw_retention_days / stats_retention_days now
```

Exports are written to `storage.csv_directory` (default `data/exports/`) as
UTF-8 with a BOM (`utf-8-sig`) so Excel opens them correctly, with header
`timestamp,device_name,mac,ip,domain,query_type,status`.

### Windows auto-start

Run from an elevated Command Prompt:

```bat
scripts\install.bat
```

See `docs/WINDOWS_SETUP.md` for the full walkthrough, and
`scripts\start.bat` / `scripts\stop.bat` / `scripts\uninstall.bat` to control
the scheduled tasks afterward.

## Hardware integration notes

This repository was developed and tested in a sandboxed environment without
access to the real Netis WF2780 router or a physical Windows 10 netbook.
Everything that does not require that specific hardware has been exercised:
the DNS engine (unit tests simulate UDP/TCP clients and a mock upstream
server), storage/retention/CSV export, ARP-table parsing (against static
fixture text for both Windows and Unix formats), and the dashboard (via
Flask's test client, including authentication gating). `docs/NETWORK_SETUP.md`
documents the exact manual steps and checks required before pointing real
devices at this system; they must be carried out and verified by hand on the
target network before relying on it.

