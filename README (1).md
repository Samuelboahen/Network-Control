# LAN Watch

A simple desktop app for seeing which devices are on your local network,
naming them, and blocking one from network access where your router
supports it.

**Use this only on a network you own or are authorized to administer** —
your own home or office Wi-Fi/LAN. It isn't built or intended for use on
a network you merely share with others (school, workplace, a cafe), and
blocking devices there without the network owner's permission would
likely break their rules or the law.

## What it does

- **Scan**: pings every address on your local subnet, then reads your
  computer's own ARP cache to find each device's IP and MAC address, and
  tries a reverse-DNS hostname lookup and a best-effort vendor guess from
  the MAC. This is read-only discovery of devices already on the network
  — it doesn't send anything else or touch any other machine.
- **Auto-rescan**: tick the checkbox to rescan automatically every N
  seconds (default 60), so the list stays current without clicking Rescan.
- **New-device alerts**: a toast pops up when a device not seen before
  appears on the network.
- **Find box**: filters the list live by name, IP, MAC or vendor.
- **Sortable columns**: click a column heading to sort by it; click again
  to reverse.
- **Device history**: "Details..." shows a device's first-seen and
  last-seen times alongside its IP/MAC/vendor and block status.
- **Export to CSV**: File -> Export device list, for record-keeping or
  sharing with someone else managing the network.
- **Name devices**: give each MAC a nickname ("Mom's laptop") that's
  remembered between scans, stored locally in `~/.lan_watch/devices.json`.
- **Block / unblock**: three ways to apply a block, picked in *Router
  settings*:
  1. **Manual** (default, always available) — opens your router's admin
     page; you add the device's MAC under its Parental Controls / Access
     Control / MAC-filter screen. There is no single API across router
     brands, so this is the only option guaranteed to work everywhere.
  2. **OpenWrt/LEDE over SSH** — if your router runs OpenWrt, this runs
     the same `uci` firewall commands you could type yourself over SSH.
  3. **MikroTik RouterOS over SSH** — adds/removes a bridge filter rule
     the same way you would in Winbox or the RouterOS terminal.

  Options 2 and 3 need your router's own SSH admin credentials (entered
  in Router settings, stored locally in `~/.lan_watch/config.json` —
  *not* encrypted, so only use this on a machine you trust) and the
  `paramiko` package.

## Setup

Requires Python 3.9+.

```bash
# optional, only needed for the SSH-based router drivers:
pip install paramiko

python3 lan_watch.py
```

Tkinter (the GUI toolkit) ships with the official Python installers for
Windows and macOS. On Linux, if `import tkinter` fails, install it with
your package manager first, e.g. `sudo apt install python3-tk`.

No admin/root privileges are needed to scan: it only calls the system's
own `ping` and `arp` commands, not raw sockets.

## Files

| File | Purpose |
|---|---|
| `lan_watch.py` | The GUI app — run this. |
| `scanner.py` | Ping sweep + ARP cache reading. |
| `oui.py` | Small offline MAC-vendor lookup table. |
| `router_drivers.py` | Manual / OpenWrt / MikroTik blocking. |
| `BUILD_EXE.md` | How to build a Windows `.exe` (via GitHub Actions or locally). |
| `.github/workflows/build-windows.yml` | Builds the `.exe` automatically on GitHub. |

## Limits, honestly

- The vendor list is a few hundred common prefixes, not a full database —
  expect "Unknown" for less common devices.
- A device that's been quiet for a while may not show a MAC if it's
  aged out of the ARP cache and doesn't answer the ping (e.g. it's
  asleep, or its OS ignores ICMP).
- Manual blocking doesn't automate your router's web UI — that would mean
  storing and replaying your router password against a form this app
  doesn't control, which is a worse idea than it sounds. Opening the page
  for you is the safer, honest version of "one click."
- SSH blocking only covers OpenWrt and MikroTik, since those are the
  common home-router platforms with a real, documented management
  channel. Stock firmware from TP-Link, Netgear, Asus, etc. doesn't
  expose one, so Manual is the only option there.
