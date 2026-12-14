"""Router-side blocking drivers.

There is no single API that works across consumer router brands (TP-Link,
Netgear, Asus stock firmware and the like each have their own, mostly
undocumented, web admin panel). Rather than screen-scrape an arbitrary
vendor's login form -- fragile, and it means storing and replaying your
router password against a page this app doesn't control -- this app ships:

  * A "Manual" driver that always works: it shows the device's MAC/IP and
    opens your router's own admin page, where you add the block yourself
    (every consumer router has a MAC-filter or "block device" screen
    somewhere in its UI, usually under Parental Controls / Access Control).

  * Two optional drivers for router firmware that exposes a real, documented
    management channel you can reach over SSH with your own credentials:
    OpenWrt/LEDE (uci firewall) and MikroTik RouterOS. Both require you to
    already have SSH access to your router and the `paramiko` package
    installed (`pip install paramiko`). Nothing is scraped or guessed here;
    both run the same commands you could type yourself over SSH.

Use any of this only on a network you own or are authorized to administer.
"""
from __future__ import annotations

import webbrowser
from dataclasses import dataclass


class DriverError(Exception):
    pass


@dataclass
class ManualDriver:
    """Always available. Doesn't block anything itself -- it hands you
    what you need to do it in your router's own admin UI."""
    gateway_ip: str

    def describe(self) -> str:
        return (
            "Manual (opens your router's admin page)\n\n"
            "Most home routers block a device under Parental Controls, "
            "Access Control, or a MAC Filter / Address Filter screen. "
            "Log in with your router's admin password (not your Wi-Fi "
            "password) and add the MAC address shown there."
        )

    def open_admin_page(self) -> None:
        webbrowser.open(f"http://{self.gateway_ip}/")

    def block(self, mac: str) -> str:
        self.open_admin_page()
        return (
            f"Opened http://{self.gateway_ip}/ in your browser. "
            f"Add MAC {mac} to the block / deny list there."
        )

    def unblock(self, mac: str) -> str:
        self.open_admin_page()
        return (
            f"Opened http://{self.gateway_ip}/ in your browser. "
            f"Remove MAC {mac} from the block / deny list there."
        )


def _ssh_client(host: str, username: str, password: str):
    try:
        import paramiko
    except ImportError as e:
        raise DriverError(
            "This driver needs the 'paramiko' package. Install it with:\n"
            "    pip install paramiko"
        ) from e
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(host, username=username, password=password, timeout=6)
    return client


def _run(client, cmd: str) -> str:
    _in, out, err = client.exec_command(cmd, timeout=10)
    out_text = out.read().decode(errors="replace")
    err_text = err.read().decode(errors="replace")
    if err_text.strip():
        return out_text + "\n" + err_text
    return out_text


@dataclass
class OpenWrtSSHDriver:
    """Blocks a MAC via OpenWrt/LEDE's `uci` firewall config over SSH.
    Requires SSH enabled on the router (it is, by default, on stock
    OpenWrt) and the admin credentials you already use to manage it."""
    host: str
    username: str = "root"
    password: str = ""

    RULE_PREFIX = "lanwatch_block_"

    def describe(self) -> str:
        return (
            "OpenWrt / LEDE over SSH\n\n"
            "Adds a firewall rule (uci) that drops traffic from the "
            "device's MAC address, then applies it. Needs SSH access to "
            "the router with an account that can run `uci` and `fw4`/"
            "`fwall3` reload commands (the router's own admin account "
            "normally can)."
        )

    def _rule_name(self, mac: str) -> str:
        return self.RULE_PREFIX + mac.replace(":", "")

    def block(self, mac: str) -> str:
        client = _ssh_client(self.host, self.username, self.password)
        try:
            name = self._rule_name(mac)
            cmd = (
                f"uci show firewall | grep -q \"'{name}'\" || "
                f"uci add firewall rule >/dev/null && "
                f"uci rename firewall.@rule[-1]='{name}' && "
                f"uci set firewall.{name}.name='LAN Watch block {mac}' && "
                f"uci set firewall.{name}.src='lan' && "
                f"uci set firewall.{name}.src_mac='{mac}' && "
                f"uci set firewall.{name}.target='REJECT' && "
                f"uci commit firewall && "
                f"(/etc/init.d/firewall reload || fw4 reload)"
            )
            out = _run(client, cmd)
            return f"Blocked {mac} on {self.host}.\n{out}".strip()
        finally:
            client.close()

    def unblock(self, mac: str) -> str:
        client = _ssh_client(self.host, self.username, self.password)
        try:
            name = self._rule_name(mac)
            cmd = (
                f"uci delete firewall.{name} 2>/dev/null; "
                f"uci commit firewall && "
                f"(/etc/init.d/firewall reload || fw4 reload)"
            )
            out = _run(client, cmd)
            return f"Unblocked {mac} on {self.host}.\n{out}".strip()
        finally:
            client.close()


@dataclass
class MikroTikSSHDriver:
    """Blocks a MAC via a RouterOS bridge filter rule over SSH, using the
    standard RouterOS CLI (the same commands you'd type in Winbox/terminal)."""
    host: str
    username: str = "admin"
    password: str = ""

    def describe(self) -> str:
        return (
            "MikroTik RouterOS over SSH\n\n"
            "Adds a bridge filter rule that drops frames from the "
            "device's MAC address. Needs SSH access to RouterOS with an "
            "account that can edit bridge filter rules."
        )

    def _comment(self, mac: str) -> str:
        return f"lanwatch-block-{mac}"

    def block(self, mac: str) -> str:
        client = _ssh_client(self.host, self.username, self.password)
        try:
            comment = self._comment(mac)
            cmd = (
                f'/interface bridge filter add chain=forward '
                f'src-mac-address={mac} action=drop comment="{comment}"'
            )
            out = _run(client, cmd)
            return f"Blocked {mac} on {self.host}.\n{out}".strip()
        finally:
            client.close()

    def unblock(self, mac: str) -> str:
        client = _ssh_client(self.host, self.username, self.password)
        try:
            comment = self._comment(mac)
            find = _run(
                client,
                f'/interface bridge filter print where comment="{comment}"',
            )
            ids = [line.split()[0] for line in find.splitlines() if line.strip()[:1].isdigit()]
            for i in ids:
                _run(client, f"/interface bridge filter remove {i}")
            return f"Unblocked {mac} on {self.host}."
        finally:
            client.close()
