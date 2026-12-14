"""Pure-stdlib LAN discovery: a ping sweep followed by reading the OS's own
ARP cache to map IP -> MAC. No raw sockets, no admin/root privileges, and
no third-party packages -- it only shells out to the system's built-in
`ping` and `arp` commands, which read-only discover devices already using
the network. It does not transmit anything else or touch any other host.
"""
from __future__ import annotations

import ipaddress
import platform
import re
import socket
import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from oui import vendor_for

PING_TIMEOUT_S = 1
MAX_WORKERS = 64


@dataclass
class Device:
    ip: str
    mac: str
    hostname: str
    vendor: str


def local_ipv4_and_prefix() -> tuple[str, int]:
    """Best-effort local IPv4 address and a /24 prefix length to scan.
    Uses a UDP 'connect' (sends no packet) to learn which interface the OS
    would use to reach the internet, which is the usual way to find the
    machine's own LAN address without extra libraries."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
    except OSError:
        ip = socket.gethostbyname(socket.gethostname())
    finally:
        s.close()
    return ip, 24


def _ping_cmd(ip: str) -> list[str]:
    if platform.system().lower().startswith("win"):
        return ["ping", "-n", "1", "-w", str(PING_TIMEOUT_S * 1000), ip]
    return ["ping", "-c", "1", "-W", str(PING_TIMEOUT_S), ip]


def _ping(ip: str) -> bool:
    try:
        r = subprocess.run(
            _ping_cmd(ip), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=PING_TIMEOUT_S + 1,
        )
        return r.returncode == 0
    except Exception:
        return False


_ARP_LINE = re.compile(
    r"(?P<ip>\d{1,3}(?:\.\d{1,3}){3}).{0,40}?"
    r"(?P<mac>(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2})"
)


def read_arp_table() -> dict[str, str]:
    """Parse the OS's own ARP cache (populated by the ping sweep and any
    other recent traffic) into {ip: mac}. Format differs by OS, so this
    uses a loose regex rather than assuming one layout."""
    try:
        out = subprocess.run(
            ["arp", "-a"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=5, text=True,
        ).stdout
    except Exception:
        return {}
    table: dict[str, str] = {}
    for line in out.splitlines():
        m = _ARP_LINE.search(line)
        if m:
            mac = m.group("mac").replace("-", ":").upper()
            table[m.group("ip")] = mac
    return table


def _hostname_for(ip: str) -> str:
    try:
        return socket.gethostbyaddr(ip)[0]
    except Exception:
        return ""


def scan() -> list[Device]:
    """Ping-sweep the local /24, then read the ARP cache for IP->MAC, and
    resolve a hostname where reverse DNS answers. Returns devices found
    either by a ping reply or by already being in the ARP cache (e.g. the
    gateway, or something that sent traffic a moment ago)."""
    my_ip, prefix = local_ipv4_and_prefix()
    net = ipaddress.ip_network(f"{my_ip}/{prefix}", strict=False)
    hosts = [str(h) for h in net.hosts()]

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        list(pool.map(_ping, hosts))

    arp = read_arp_table()
    live_ips = set(arp) | {my_ip}

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        names = dict(zip(live_ips, pool.map(_hostname_for, live_ips)))

    devices = []
    for ip in sorted(live_ips, key=lambda x: tuple(int(p) for p in x.split("."))):
        mac = arp.get(ip, "")
        devices.append(Device(
            ip=ip,
            mac=mac,
            hostname=names.get(ip) or ("This computer" if ip == my_ip else ""),
            vendor=vendor_for(mac) if mac else "",
        ))
    return devices
