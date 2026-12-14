"""LAN Watch -- a simple desktop app to see who's on your network and,
on routers that support it, block a device's access.

Run only on a network you own or are authorized to administer.

Usage:
    python3 lan_watch.py

No third-party packages are required to scan. Blocking via SSH (OpenWrt
or MikroTik) additionally needs:
    pip install paramiko
"""
from __future__ import annotations

import csv
import json
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from router_drivers import ManualDriver, MikroTikSSHDriver, OpenWrtSSHDriver, DriverError
from scanner import Device, local_ipv4_and_prefix, scan

APP_VERSION = "1.1"
APP_DIR = Path.home() / ".lan_watch"
STATE_FILE = APP_DIR / "devices.json"
CONFIG_FILE = APP_DIR / "config.json"
AUTO_RESCAN_DEFAULT_S = 60


def when(ts: float | None) -> str:
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text())
    except Exception:
        return default


def save_json(path: Path, data) -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2))


class LanWatch(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("LAN Watch")
        self.geometry("880x480")
        self.minsize(640, 360)

        self.known: dict[str, dict] = load_json(STATE_FILE, {})  # by MAC
        self.config_data: dict = load_json(CONFIG_FILE, {"driver": "manual"})
        self.devices: list[Device] = []
        self.gateway_ip, _ = local_ipv4_and_prefix()
        self.gateway_ip = self.gateway_ip.rsplit(".", 1)[0] + ".1"

        self._sort_col = "nickname"
        self._sort_reverse = False
        self._auto_job = None
        self._seen_before: set[str] = set(self.known.keys())
        self._first_scan = True

        self._build_ui()
        self.after(200, self.rescan)
        if self.auto_var.get():
            self._toggle_auto()

    # ---------- UI ----------
    def _build_ui(self):
        menubar = tk.Menu(self)
        filemenu = tk.Menu(menubar, tearoff=0)
        filemenu.add_command(label="Export device list as CSV...", command=self.export_csv)
        filemenu.add_separator()
        filemenu.add_command(label="Exit", command=self.destroy)
        menubar.add_cascade(label="File", menu=filemenu)
        helpmenu = tk.Menu(menubar, tearoff=0)
        helpmenu.add_command(label="About LAN Watch", command=self.show_about)
        menubar.add_cascade(label="Help", menu=helpmenu)
        self.config(menu=menubar)

        top = ttk.Frame(self, padding=8)
        top.pack(fill="x")
        ttk.Button(top, text="Rescan", command=self.rescan).pack(side="left")

        self.auto_var = tk.BooleanVar(value=bool(self.config_data.get("auto_rescan", False)))
        ttk.Checkbutton(
            top, text="Auto-rescan every", variable=self.auto_var, command=self._toggle_auto,
        ).pack(side="left", padx=(12, 2))
        self.interval_var = tk.StringVar(value=str(self.config_data.get("auto_rescan_s", AUTO_RESCAN_DEFAULT_S)))
        ttk.Spinbox(top, from_=10, to=3600, width=5, textvariable=self.interval_var,
                    command=self._toggle_auto).pack(side="left")
        ttk.Label(top, text="sec").pack(side="left", padx=(2, 0))

        ttk.Label(top, text="Find:").pack(side="left", padx=(16, 2))
        self.filter_var = tk.StringVar()
        self.filter_var.trace_add("write", lambda *_: self._render())
        ttk.Entry(top, textvariable=self.filter_var, width=20).pack(side="left")

        self.status_var = tk.StringVar(value="Ready.")
        ttk.Label(top, textvariable=self.status_var).pack(side="left", padx=10)
        ttk.Button(top, text="Router settings...", command=self.open_settings).pack(side="right")

        cols = ("nickname", "ip", "mac", "vendor", "state")
        self.tree = ttk.Treeview(self, columns=cols, show="headings", selectmode="browse")
        headers = {"nickname": "Device", "ip": "IP address", "mac": "MAC address",
                   "vendor": "Vendor", "state": "Status"}
        widths = {"nickname": 220, "ip": 130, "mac": 150, "vendor": 160, "state": 100}
        for c in cols:
            self.tree.heading(c, text=headers[c], command=lambda c=c: self._sort_by(c))
            self.tree.column(c, width=widths[c], anchor="w")
        self.tree.pack(fill="both", expand=True, padx=8, pady=(0, 8))

        bottom = ttk.Frame(self, padding=(8, 0, 8, 8))
        bottom.pack(fill="x")
        ttk.Button(bottom, text="Rename...", command=self.rename_selected).pack(side="left")
        self.block_btn = ttk.Button(bottom, text="Block", command=self.block_selected)
        self.block_btn.pack(side="left", padx=6)
        self.unblock_btn = ttk.Button(bottom, text="Unblock", command=self.unblock_selected)
        self.unblock_btn.pack(side="left")
        ttk.Button(bottom, text="Details...", command=self.show_details).pack(side="left", padx=6)
        ttk.Label(
            bottom,
            text="Only use this on a network you own or administer.",
        ).pack(side="right")

    def _toast(self, message: str):
        win = tk.Toplevel(self)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        ttk.Label(win, text=message, padding=10, background="#2e2e38", foreground="#fff").pack()
        self.update_idletasks()
        x = self.winfo_rootx() + self.winfo_width() - 320
        y = self.winfo_rooty() + 40
        win.geometry(f"+{max(x,0)}+{max(y,0)}")
        win.after(4000, win.destroy)

    def _toggle_auto(self):
        try:
            secs = max(10, int(self.interval_var.get()))
        except ValueError:
            secs = AUTO_RESCAN_DEFAULT_S
            self.interval_var.set(str(secs))
        self.config_data["auto_rescan"] = self.auto_var.get()
        self.config_data["auto_rescan_s"] = secs
        save_json(CONFIG_FILE, self.config_data)
        if self._auto_job:
            self.after_cancel(self._auto_job)
            self._auto_job = None
        if self.auto_var.get():
            self._auto_job = self.after(secs * 1000, self._auto_tick)

    def _auto_tick(self):
        self.rescan()
        if self.auto_var.get():
            secs = max(10, int(self.interval_var.get() or AUTO_RESCAN_DEFAULT_S))
            self._auto_job = self.after(secs * 1000, self._auto_tick)

    # ---------- scanning ----------
    def rescan(self):
        self.status_var.set("Scanning...")
        threading.Thread(target=self._scan_worker, daemon=True).start()

    def _scan_worker(self):
        try:
            devices = scan()
        except Exception as e:
            self.after(0, lambda: self.status_var.set(f"Scan failed: {e}"))
            return
        self.after(0, lambda: self._apply_scan(devices))

    def _apply_scan(self, devices: list[Device]):
        self.devices = devices
        now = time.time()
        new_found = []
        for d in devices:
            key = d.mac or d.ip
            rec = self.known.setdefault(key, {})
            if key not in self._seen_before:
                new_found.append(d)
                self._seen_before.add(key)
                rec["first_seen"] = now
            rec["last_seen"] = now
        save_json(STATE_FILE, self.known)

        self._render()
        n = len(devices)
        self.status_var.set(f"Found {n} device(s) at {time.strftime('%H:%M:%S')}.")

        if new_found and not self._first_scan:
            names = ", ".join((d.hostname or d.ip) for d in new_found[:3])
            extra = "" if len(new_found) <= 3 else f" (+{len(new_found) - 3} more)"
            self._toast(f"New on the network: {names}{extra}")
        self._first_scan = False

    def _visible_rows(self) -> list[Device]:
        term = self.filter_var.get().strip().lower()
        rows = self.devices
        if term:
            def match(d: Device) -> bool:
                key = d.mac or d.ip
                nickname = self.known.get(key, {}).get("nickname", "")
                hay = " ".join([nickname, d.hostname, d.ip, d.mac, d.vendor]).lower()
                return term in hay
            rows = [d for d in rows if match(d)]

        def sort_key(d: Device):
            key = d.mac or d.ip
            rec = self.known.get(key, {})
            col = self._sort_col
            if col == "nickname":
                return (rec.get("nickname") or d.hostname or "").lower()
            if col == "ip":
                return tuple(int(p) for p in d.ip.split(".")) if d.ip.count(".") == 3 else (0,)
            if col == "mac":
                return d.mac
            if col == "vendor":
                return d.vendor.lower()
            if col == "state":
                return rec.get("blocked", False)
            return ""
        return sorted(rows, key=sort_key, reverse=self._sort_reverse)

    def _sort_by(self, col: str):
        if self._sort_col == col:
            self._sort_reverse = not self._sort_reverse
        else:
            self._sort_col, self._sort_reverse = col, False
        self._render()

    def _render(self):
        self.tree.delete(*self.tree.get_children())
        for d in self._visible_rows():
            key = d.mac or d.ip
            rec = self.known.get(key, {})
            nickname = rec.get("nickname") or d.hostname or "(unknown device)"
            blocked = rec.get("blocked", False)
            state = "Blocked" if blocked else ("Online" if d.mac or d.ip else "")
            tag = "blocked" if blocked else ""
            self.tree.insert(
                "", "end", iid=key, tags=(tag,),
                values=(nickname, d.ip, d.mac or "(no ARP entry)", d.vendor, state),
            )
        self.tree.tag_configure("blocked", foreground="#b33")

    def _selected_device(self) -> Device | None:
        sel = self.tree.selection()
        if not sel:
            return None
        key = sel[0]
        for d in self.devices:
            if (d.mac or d.ip) == key:
                return d
        return None

    def show_details(self):
        d = self._selected_device()
        if not d:
            messagebox.showinfo("LAN Watch", "Select a device first.")
            return
        key = d.mac or d.ip
        rec = self.known.get(key, {})
        messagebox.showinfo(
            "Device details",
            f"{rec.get('nickname') or d.hostname or '(unknown device)'}\n\n"
            f"IP address: {d.ip}\n"
            f"MAC address: {d.mac or '(none this scan)'}\n"
            f"Vendor (best guess): {d.vendor or 'Unknown'}\n"
            f"First seen: {when(rec.get('first_seen'))}\n"
            f"Last seen: {when(rec.get('last_seen'))}\n"
            f"Blocked: {'Yes' if rec.get('blocked') else 'No'}",
        )

    def export_csv(self):
        path = filedialog.asksaveasfilename(
            defaultextension=".csv", filetypes=[("CSV file", "*.csv")],
            initialfile="lan_watch_devices.csv",
        )
        if not path:
            return
        with open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["Device", "IP address", "MAC address", "Vendor", "Status",
                        "First seen", "Last seen"])
            for d in self._visible_rows():
                key = d.mac or d.ip
                rec = self.known.get(key, {})
                w.writerow([
                    rec.get("nickname") or d.hostname or "(unknown device)",
                    d.ip, d.mac, d.vendor,
                    "Blocked" if rec.get("blocked") else "Online",
                    when(rec.get("first_seen")), when(rec.get("last_seen")),
                ])
        self.status_var.set(f"Exported to {path}")

    def show_about(self):
        messagebox.showinfo(
            "About LAN Watch",
            f"LAN Watch {APP_VERSION}\n\n"
            "A simple desktop app for seeing who's on your network and "
            "blocking a device where your router supports it.\n\n"
            "Use only on a network you own or are authorized to administer.",
        )

    # ---------- device actions ----------
    def rename_selected(self):
        d = self._selected_device()
        if not d:
            messagebox.showinfo("LAN Watch", "Select a device first.")
            return
        key = d.mac or d.ip
        current = self.known.get(key, {}).get("nickname", "")
        name = simpledialog.askstring("Rename device", "Name for this device:", initialvalue=current)
        if name is None:
            return
        self.known.setdefault(key, {})["nickname"] = name.strip()
        save_json(STATE_FILE, self.known)
        self._render()

    def _driver(self):
        kind = self.config_data.get("driver", "manual")
        if kind == "openwrt":
            c = self.config_data.get("openwrt", {})
            return OpenWrtSSHDriver(c.get("host", self.gateway_ip), c.get("username", "root"), c.get("password", ""))
        if kind == "mikrotik":
            c = self.config_data.get("mikrotik", {})
            return MikroTikSSHDriver(c.get("host", self.gateway_ip), c.get("username", "admin"), c.get("password", ""))
        return ManualDriver(self.gateway_ip)

    def block_selected(self):
        self._apply_block(True)

    def unblock_selected(self):
        self._apply_block(False)

    def _apply_block(self, blocking: bool):
        d = self._selected_device()
        if not d:
            messagebox.showinfo("LAN Watch", "Select a device first.")
            return
        if not d.mac:
            messagebox.showwarning(
                "LAN Watch",
                "No MAC address for this device yet (it may not have "
                "responded to the scan). Rescan and try again.",
            )
            return
        if blocking and not messagebox.askyesno(
            "Confirm block",
            f"Block {d.hostname or d.ip} ({d.mac}) from the network?\n\n"
            "Only do this on a network you own or are authorized to administer.",
        ):
            return

        driver = self._driver()
        action = driver.block if blocking else driver.unblock

        def worker():
            try:
                msg = action(d.mac)
                ok = True
            except DriverError as e:
                msg = str(e)
                ok = False
            except Exception as e:
                msg = f"Unexpected error: {e}"
                ok = False
            self.after(0, lambda: self._after_block(d, blocking, ok, msg))

        threading.Thread(target=worker, daemon=True).start()

    def _after_block(self, d: Device, blocking: bool, ok: bool, msg: str):
        if ok and not isinstance(self._driver(), ManualDriver):
            key = d.mac or d.ip
            self.known.setdefault(key, {})["blocked"] = blocking
            save_json(STATE_FILE, self.known)
            self._render()
        messagebox.showinfo("LAN Watch", msg)

    # ---------- settings ----------
    def open_settings(self):
        SettingsDialog(self, self.config_data, self.gateway_ip, self._save_settings)

    def _save_settings(self, cfg: dict):
        self.config_data = cfg
        save_json(CONFIG_FILE, cfg)


class SettingsDialog(tk.Toplevel):
    def __init__(self, parent, cfg: dict, gateway_ip: str, on_save):
        super().__init__(parent)
        self.title("Router settings")
        self.resizable(False, False)
        self.on_save = on_save
        self.cfg = dict(cfg)

        ttk.Label(
            self,
            text="How should blocking reach your router?",
            font=("", 10, "bold"),
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=10, pady=(10, 4))

        self.driver_var = tk.StringVar(value=cfg.get("driver", "manual"))
        for i, (value, label) in enumerate([
            ("manual", "Manual - open my router's admin page"),
            ("openwrt", "OpenWrt / LEDE router, over SSH"),
            ("mikrotik", "MikroTik RouterOS, over SSH"),
        ]):
            ttk.Radiobutton(
                self, text=label, value=value, variable=self.driver_var,
                command=self._refresh,
            ).grid(row=1 + i, column=0, columnspan=2, sticky="w", padx=20)

        row = 4
        self.fields: dict[str, dict[str, tk.Entry]] = {}
        for kind, defaults in [("openwrt", {"host": gateway_ip, "username": "root", "password": ""}),
                                ("mikrotik", {"host": gateway_ip, "username": "admin", "password": ""})]:
            frame = ttk.LabelFrame(self, text=kind.capitalize() + " credentials")
            frame.grid(row=row, column=0, columnspan=2, sticky="we", padx=10, pady=6)
            entries = {}
            saved = cfg.get(kind, {})
            for j, key in enumerate(["host", "username", "password"]):
                ttk.Label(frame, text=key.capitalize() + ":").grid(row=j, column=0, sticky="e", padx=4, pady=2)
                e = ttk.Entry(frame, show="*" if key == "password" else "")
                e.insert(0, str(saved.get(key, defaults[key])))
                e.grid(row=j, column=1, sticky="we", padx=4, pady=2)
                entries[key] = e
            self.fields[kind] = entries
            row += 1

        btns = ttk.Frame(self)
        btns.grid(row=row, column=0, columnspan=2, pady=10)
        ttk.Button(btns, text="Save", command=self._save).pack(side="left", padx=6)
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="left")

        self._refresh()

    def _refresh(self):
        active = self.driver_var.get()
        for kind, entries in self.fields.items():
            state = "normal" if kind == active else "disabled"
            for e in entries.values():
                e.configure(state=state)

    def _save(self):
        cfg = {"driver": self.driver_var.get()}
        for kind, entries in self.fields.items():
            cfg[kind] = {k: e.get() for k, e in entries.items()}
        self.on_save(cfg)
        self.destroy()


if __name__ == "__main__":
    LanWatch().mainloop()
