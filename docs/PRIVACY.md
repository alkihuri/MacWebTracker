# Privacy

Mac Web Tracker is designed for monitoring your own network and devices
whose owners have agreed to be monitored. Read this before deploying it.

## What is recorded

- The normalized domain name requested (e.g. `youtube.com`), DNS query type
  (A/AAAA/CNAME/etc.), a timestamp, the client IP, and (when resolvable) the
  associated device name/MAC.
- An aggregated per-device, per-domain request count and first/last-seen
  timestamps.

## What is never recorded

- Full URLs, query strings, search terms, or page content.
- DNS TXT record contents or any other DNS record payload.
- Raw DNS packets/wire data.
- Passwords or any other application-layer data — this system only observes
  DNS queries, never the traffic that follows.

## What a DNS event does and does not mean

- A recorded DNS query means a device's operating system or an application
  resolved a domain name. It does **not** prove the user visited a page,
  clicked a link, or that the connection succeeded.
- The **absence** of a DNS event does **not** mean a domain was not
  visited — see the limitations below.

## Known observability limits

This system can only see plaintext DNS queries sent to it. It intentionally
does not attempt to bypass any of the following, and you should assume any
device using them is largely or fully invisible to this tool:

- **DNS over HTTPS (DoH)** / **DNS over TLS (DoT)**: encrypts and often
  redirects DNS queries to a different, fixed server (e.g. a browser's
  built-in DoH resolver), bypassing the local DNS server entirely.
- **VPNs**: typically tunnel all traffic, including DNS, to a remote
  network.
- **iCloud Private Relay** / similar: anonymizes and reroutes DNS and
  traffic through Apple's relay infrastructure.
- **Android Private DNS**: when set to a specific provider, bypasses
  DHCP-provided DNS entirely.
- **iOS "Private Wi-Fi Address"**: randomizes the device's MAC address per
  network (and periodically), which breaks stable MAC/IP correlation unless
  the user disables it for the trusted network.
- **On-device DNS caching**: a device may not repeat a DNS query for a
  domain it already has cached, even if the user visits it again.

## Device allowlisting and consent

- No device is monitored unless an operator explicitly registers it and
  enables monitoring (`enabled = true`). New devices are never auto-enabled.
- IP-to-MAC mapping from ARP is never treated as guaranteed-correct; if it
  cannot be reliably established, the system records `UNKNOWN` rather than
  guessing an identity.
- This tool must only be used on networks and devices you own or have
  explicit, informed consent to monitor.

## Dashboard access

- The dashboard requires a password set explicitly via
  `python main.py set-dashboard-password`; there is no default or bypass.
- The dashboard listens on `127.0.0.1` only by default. Exposing it on the
  LAN is an explicit configuration change, not the default behavior.
