# Windows 10 setup

## Prerequisites

- Windows 10, Python 3.11+ installed and on `PATH`.
- Administrator access (only needed once, to bind port 53 and register
  scheduled tasks).

## 1. Install dependencies

```bat
cd C:\path\to\MacWebTracker
pip install -r requirements.txt
```

## 2. Configure

Edit `config.yaml`:
- `network.listen_ip`: the netbook's actual, verified IP (see
  `NETWORK_SETUP.md`) — do not guess this.
- `dns.upstream`: upstream DNS resolver (default `1.1.1.1`).
- `dashboard.host`/`dashboard.port`: keep `127.0.0.1` unless you have
  explicitly decided to expose the dashboard on the LAN with authentication.

## 3. Initialize the database and register devices

```bat
python main.py init-db
python main.py add-device "Test Phone" AA:BB:CC:11:22:33 --ip 192.168.15.30
python main.py enable 1
```

Devices are always created disabled; enable monitoring explicitly only for
devices whose owners have agreed to it.

## 4. Set the dashboard password (required before using the dashboard)

```bat
python main.py set-dashboard-password
```

There is no default password; the dashboard refuses access until this is
run at least once.

## 5. Run manually (first-time verification)

```bat
python main.py serve-dns
```

In a second window:

```bat
python main.py serve-dashboard
```

Open `http://127.0.0.1:5000` and confirm the login page requires a
password. Press `Ctrl+C` in each window to stop.

## 6. Install for automatic startup

Run as Administrator:

```bat
scripts\install.bat
```

This registers two Task Scheduler entries (`MacWebTracker-DNS`,
`MacWebTracker-Dashboard`) that start at boot (`ONSTART`). Use
`scripts\start.bat` / `scripts\stop.bat` to control them without a reboot,
and `scripts\uninstall.bat` to remove them (data and logs are preserved).

## 7. Firewall

Windows Firewall will prompt the first time `python.exe` binds to UDP/TCP
port 53. Allow it for **Private networks only** — do not allow it on Public
networks, since this must not become an open resolver reachable from
outside the trusted LAN.

## 8. Verify after a reboot

1. Reboot the netbook.
2. From another device, run `nslookup example.com 192.168.15.10` (or your
   configured `listen_ip`) and confirm a normal answer is returned.
3. Open the dashboard and confirm new events for enabled devices appear.
