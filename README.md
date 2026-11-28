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

The repository contains the Phase 1 foundation (device allowlisting, domain
validation, SQLite event persistence) and the Phase 2 DNS engine: a UDP/TCP
DNS forwarder (`core/dns_server.py`, `core/dns_forwarder.py`) that relays
queries to a configurable upstream resolver, applies a bounded/TTL answer
cache (`core/dns_cache.py`), limits concurrent in-flight requests, answers
`REFUSED` to clients outside the configured trusted subnet (never an open
resolver), and only records DNS metadata for devices that are registered and
explicitly enabled. The dashboard, CSV export, Windows startup scripts, and
router setup remain follow-on work; this is not yet a complete tracker.

Python 3.11+ is required. Run the tests from the repository root:

```console
python -m unittest discover -s tests -v
```

Initialize the database and register consented devices with the CLI:

```console
python main.py init-db
python main.py add-device "Test phone" AA:BB:CC:11:22:33 --ip 192.168.15.30
python main.py list-devices
python main.py enable 1
```

Newly registered devices are disabled until explicitly enabled. The CLI writes
rotating operational logs to `logs/system.log`; it does not place DNS names,
device addresses, or packet data in those logs.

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
