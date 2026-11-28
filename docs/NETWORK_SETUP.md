# Network setup (Netis WF2780, firmware V2.2.43240)

This guide describes a safe, manual, verify-before-use setup. It does not
assume any undocumented router API, and no automated tooling in this
repository changes router settings.

## 1. Confirm the netbook's actual network identity

Before relying on any assumed IP address:

1. On the netbook, run `ipconfig /all` and note the actual IPv4 address and
   the MAC address ("Physical Address") of the active network adapter.
2. Log in to the router's web admin page (typically `http://192.168.15.1`)
   and check **DHCP Client List** / **Address Reservation** to confirm:
   - The netbook's IP is not already leased to another device.
   - It does not collide with the existing reservation
     `192.168.15.20` (MAC `8e:5d:f2:78:6b:68`, description `3671`) — do not
     reuse this address for the netbook.
3. If `192.168.15.10` is free and not reserved elsewhere, you may reserve it
   for the netbook's MAC address via **Address Reservation** so the lease is
   stable across reboots. This is a standard DHCP reservation, not a hidden
   feature.

## 2. Check whether the router can hand out a custom DNS server via DHCP

Netis WF2780's DHCP options should be checked directly in its admin UI
(typically under **LAN Settings** or **DHCP Server**). Do not assume a
"Primary DNS" / "Secondary DNS" field pushed to DHCP clients exists purely
based on this document — confirm it in your firmware's actual UI.

- **If the option exists:** set the primary DNS server handed out by DHCP to
  the netbook's IP (e.g. `192.168.15.10`). Only test devices you have
  explicit consent to monitor, and start with one device before rolling out
  further.
- **If the option does not exist:** fall back to manually configuring DNS on
  each consenting test device (Windows network adapter properties / Android
  Wi-Fi advanced settings / iOS Wi-Fi "Configure DNS" → Manual). This keeps
  the change local to that device and reversible.

## 3. Keep a safety net

- Do not remove or disable the router's own DNS/DHCP service — Mac Web
  Tracker forwards every query upstream (`1.1.1.1` by default), so if the
  netbook is powered off, devices still configured to use it as DNS will
  simply fail to resolve names until they fall back or are reconfigured.
  Always have a plan to revert a device's DNS setting back to automatic/
  router-provided DNS if the netbook will be off for an extended period.
- Test on one device first. Confirm DNS still resolves normally (e.g.
  `nslookup example.com`) before extending to more devices.

## 4. Known Netis WF2780 capabilities relevant to this project

Verified by this project's design, not assumed:

- DHCP Server with configurable lease range and **Address Reservation** by
  MAC — usable to keep the netbook's IP stable.
- **DHCP Client List** — usable as one (not fully trusted) source of
  IP/MAC mapping, imported manually by the operator, never auto-trusted.
- No officially documented router API is used or required by this project;
  Mac Web Tracker never talks to the router automatically.
