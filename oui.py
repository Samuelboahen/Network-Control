# Small, best-effort table of MAC OUI prefixes (first 3 bytes) to vendor
# names, for common consumer device/router/PC makers. Not exhaustive.
# Keys are uppercase "XX:XX:XX".
OUI = {
    "00:1A:11": "Google", "F4:F5:D8": "Google", "3C:5A:B4": "Google",
    "A4:77:33": "Google", "D8:6C:63": "Google",
    "00:17:C8": "Apple", "A4:5E:60": "Apple", "F0:18:98": "Apple",
    "DC:A9:04": "Apple", "88:66:5A": "Apple", "3C:06:30": "Apple",
    "AC:BC:32": "Apple", "F8:1E:DF": "Apple", "90:72:40": "Apple",
    "E0:AC:CB": "Apple", "A8:5C:2C": "Apple", "00:1E:52": "Apple",
    "F0:98:9D": "Amazon", "44:65:0D": "Amazon", "68:54:FD": "Amazon",
    "AC:63:BE": "Amazon", "50:DC:E7": "Amazon", "FC:65:DE": "Amazon",
    "B0:7F:B9": "Amazon",
    "48:D6:D5": "Samsung", "5C:0A:5B": "Samsung", "8C:71:F8": "Samsung",
    "A0:21:95": "Samsung", "D0:22:BE": "Samsung", "E8:50:8B": "Samsung",
    "FC:A1:3E": "Samsung", "00:12:FB": "Samsung",
    "B8:27:EB": "Raspberry Pi", "DC:A6:32": "Raspberry Pi",
    "E4:5F:01": "Raspberry Pi", "D8:3A:DD": "Raspberry Pi",
    "00:50:56": "VMware", "00:0C:29": "VMware", "00:1C:42": "Parallels",
    "08:00:27": "VirtualBox", "52:54:00": "QEMU/KVM",
    "00:14:22": "Dell", "D4:BE:D9": "Dell", "18:03:73": "Dell",
    "F8:B1:56": "Dell", "B0:83:FE": "Dell",
    "00:21:5A": "HP", "3C:D9:2B": "HP", "68:B5:99": "HP", "9C:8E:99": "HP",
    "00:1F:3C": "Intel", "00:15:17": "Intel", "34:13:E8": "Intel",
    "A0:A8:CD": "Intel", "7C:7A:91": "Intel",
    "00:26:B0": "Netgear", "20:E5:2A": "Netgear", "A0:04:60": "Netgear",
    "E0:91:F5": "Netgear", "2C:B0:5D": "Netgear",
    "50:C7:BF": "TP-Link", "14:CC:20": "TP-Link", "F4:F2:6D": "TP-Link",
    "B0:4E:26": "TP-Link", "A4:2B:B0": "TP-Link", "C4:E9:84": "TP-Link",
    "00:1D:0F": "Asus", "AC:22:0B": "Asus", "1C:B7:2C": "Asus",
    "2C:56:DC": "Asus", "50:46:5D": "Asus",
    "00:0C:42": "MikroTik", "4C:5E:0C": "MikroTik", "6C:3B:6B": "MikroTik",
    "D4:CA:6D": "MikroTik", "E4:8D:8C": "MikroTik",
    "00:1F:33": "Netgear", "AC:84:C6": "Ubiquiti", "24:5A:4C": "Ubiquiti",
    "78:8A:20": "Ubiquiti", "B4:FB:E4": "Ubiquiti", "DC:9F:DB": "Ubiquiti",
    "F0:9F:C2": "Ubiquiti", "68:D7:9A": "Ubiquiti",
    "DC:A6:32": "Sonos", "00:0E:58": "Sonos", "5C:AA:FD": "Sonos",
    "B8:E9:37": "Sonos", "94:9F:3E": "Sonos",
    "30:AE:A4": "Espressif (IoT)", "24:0A:C4": "Espressif (IoT)",
    "EC:FA:BC": "Espressif (IoT)", "AC:67:B2": "Espressif (IoT)",
    "CC:50:E3": "Espressif (IoT)", "A4:CF:12": "Espressif (IoT)",
    "00:17:88": "Philips Hue", "EC:B5:FA": "Philips Hue",
    "00:D0:2D": "Roku", "B0:A7:37": "Roku", "AC:3A:7A": "Roku",
    "DC:3A:5E": "Roku", "D8:31:34": "Roku",
    "40:B4:CD": "Amazon", "74:C2:46": "Amazon",
    "3C:A3:08": "LG", "00:1C:62": "LG", "A8:16:B2": "LG",
    "D4:6A:6A": "Google", "F4:F1:9E": "Google",
    "7C:D1:C3": "Microsoft", "60:45:BD": "Microsoft", "00:50:F2": "Microsoft",
}


def vendor_for(mac: str) -> str:
    """Best-effort vendor name from a MAC's OUI prefix. Returns 'Unknown'
    when the prefix isn't in this (small, non-exhaustive) table."""
    try:
        prefix = ":".join(p.zfill(2) for p in mac.split(":")[:3]).upper()
    except Exception:
        return "Unknown"
    return OUI.get(prefix, "Unknown")
