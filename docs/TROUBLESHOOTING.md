# Troubleshooting

## DNS server won't start / "address already in use"

- Port 53 is already bound by another service. On Windows, `Internet
  Connection Sharing` or another DNS tool may hold it. Check with
  `netstat -ano | findstr :53` and stop the conflicting process, or change
  `network.dns_port` in `config.yaml` (and update clients accordingly —
  most devices expect DNS on port 53).
- Confirm you started the command from an elevated (Administrator) prompt;
  binding port 53 generally requires elevated privileges on Windows.

## Devices show no events

- Check `enabled` status: `python main.py list-devices`. Devices are
  disabled by default and must be explicitly enabled.
- Confirm the device is actually sending DNS queries to the netbook's IP
  (its network adapter / router DHCP must be configured to use it — see
  `NETWORK_SETUP.md`).
- Many apps and OSes use encrypted DNS (DoH/DoT) or a VPN by default, which
  this system cannot observe — see `PRIVACY.md`.
- Confirm the device's IP matches what's registered: run
  `python main.py discover-devices` to refresh known devices' IPs from the
  OS ARP cache (this never registers new devices).

## "Upstream DNS timeout" in the logs

- The configured `dns.upstream` server is unreachable or slow. Verify
  internet connectivity and try a different upstream (e.g. `8.8.8.8`).
- This is expected to appear occasionally under network interruptions; it
  does not indicate corruption of stored data.

## Dashboard says "No dashboard password is configured"

- Run `python main.py set-dashboard-password` once, then restart
  `serve-dashboard`.

## Scheduled tasks don't start after reboot

- Run `scripts\install.bat` from an elevated prompt; `schtasks /Create`
  requires Administrator rights for `/RL HIGHEST`.
- Check Task Scheduler's history for `MacWebTracker-DNS` and
  `MacWebTracker-Dashboard` for the actual failure reason (e.g. Python not
  found on `PATH` for the scheduled task's user context).

## Database errors / "database is locked"

- The database uses WAL mode and short-lived connections to minimize lock
  contention; if you still see locking errors, make sure no other process
  (e.g. a text editor or DB browser) holds the file open, and that only one
  `serve-dns` process runs against the same database at a time.

## I disconnected the netbook and now some devices can't resolve names

- This happens only for devices that were manually or via DHCP pointed at
  the netbook as their DNS server. Revert those devices' DNS setting to
  automatic/router-provided DNS, or point them at the router/`1.1.1.1`
  directly, to restore resolution immediately.
