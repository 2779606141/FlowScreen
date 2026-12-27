"""Bounded read-only snapshot from the local FlowScreen Sensors service."""

import ctypes as c
from functools import lru_cache
import hashlib
import json
import math
import os
import re
from urllib.parse import unquote
import struct
import threading
import time

KEY = r"Global\FlowScreen.Metrics.v1"
CAP = 1024 * 1024
UNITS = dict(
    Voltage="V",
    Current="A",
    Power="W",
    Clock="MHz",
    Temperature="°C",
    Load="%",
    Frequency="Hz",
    Fan="RPM",
    Flow="L/h",
    Control="%",
    Level="%",
    Data="GB",
    SmallData="MB",
    Throughput="B/s",
    TimeSpan="s",
    Timing="ns",
    Energy="mWh",
    Noise="dBA",
    Conductivity="µS/cm",
    Humidity="%",
)
_lock = threading.Lock()
_last = 0
_sample_stamp = 0
_rows = {}
if os.name == "nt":
    dll = c.WinDLL("kernel32", use_last_error=True)
    P, U = c.c_void_p, c.c_uint32
    for func in (dll.OpenFileMappingW, dll.OpenEventW):
        func.argtypes = (U, c.c_int, c.c_wchar_p)
        func.restype = P
    dll.MapViewOfFile.argtypes = (P, U, U, U, c.c_size_t)
    dll.MapViewOfFile.restype = P
    for func in (dll.CloseHandle, dll.UnmapViewOfFile, dll.SetEvent):
        func.argtypes = (P,)


def service_online():
    if os.name != "nt":
        return False
    handle = dll.OpenFileMappingW(4, 0, KEY)
    if not handle:
        return False
    dll.CloseHandle(handle)
    return True


def _signal(suffix):
    if os.name != "nt":
        return False
    event = dll.OpenEventW(2, 0, KEY + suffix)
    if not event:
        return False
    try:
        return bool(dll.SetEvent(event))
    finally:
        dll.CloseHandle(event)


def _read():
    if os.name != "nt":
        return 0, []
    if not _signal(".Read"):
        return 0, []
    handle = dll.OpenFileMappingW(4, 0, KEY)
    if not handle:
        return 0, []
    try:
        view = dll.MapViewOfFile(handle, 4, 0, 0, CAP)
        if not view:
            return 0, []
        try:
            for _ in range(3):
                seq, length, stamp = struct.unpack("<IIQ", c.string_at(view, 16))
                if seq % 2:
                    time.sleep(0.001)
                    continue
                if (
                    not 0 < length <= CAP - 16
                    or not -1 <= time.time() - (stamp / 1e7 - 11644473600) < 6
                ):
                    break
                raw = c.string_at(view + 16, length)
                if U.from_address(view).value == seq:
                    return stamp, json.loads(raw)
        finally:
            dll.UnmapViewOfFile(view)
    finally:
        dll.CloseHandle(handle)
    return 0, []


def normalize(data):
    result = {}
    if not isinstance(data, list):
        return result
    for row in data:
        if not isinstance(row, dict) or not all(
            isinstance(row.get(k), str)
            for k in ("id", "device", "group", "name", "kind")
        ):
            continue
        kind = row["kind"]
        value = row.get("value")
        if type(value) not in (int, float) or not math.isfinite(value):
            value = None
        if kind == "Temperature" and row["group"] == "Cpu" and value == 0:
            value = None
        if (row["group"] == "SuperIO" and kind == "Temperature" and value == -1) or (
            row["name"] == "Fullscreen FPS" and value == -1
        ):
            value = None
        unit = UNITS.get(kind, "")
        if kind in ("Data", "Throughput") and value is not None:
            scale = 0
            while abs(value) >= 1024 and scale < 4:
                value /= 1024
                scale += 1
            unit = ("B", "KiB", "MiB", "GiB", "TiB")[scale] + (
                "/s" if kind == "Throughput" else ""
            )
        if row["name"] == "Fullscreen FPS":
            unit = "FPS"
        if row["name"] == "Power On Hours":
            unit = "h"
        uid = hashlib.sha256(row["id"].encode()).hexdigest()[:24]
        result[uid] = dict(
            id=uid,
            device=row["device"][:120],
            group=row["group"][:40],
            name=row["name"][:100],
            kind=kind[:40],
            unit=unit,
            value=value,
        )
    return result


def snapshot():
    global _last, _rows, _sample_stamp
    if time.monotonic() - _last >= 0.45:
        with _lock:
            if time.monotonic() - _last >= 0.45:
                try:
                    stamp, data = _read()
                    if stamp != _sample_stamp:
                        readings = normalize(data)
                        if readings:
                            readings.update(_traffic.update(data, stamp / 10_000_000))
                        _rows, _sample_stamp = readings, stamp
                except (OSError, ValueError, OverflowError, RecursionError):
                    _rows, _sample_stamp = {}, 0
                _last = time.monotonic()
    return _rows


# Ordered by display priority. Aliases are alternatives, never separate
# choices. Keep original IDs so old layouts can still use the full snapshot.
_CPU = (
    (
        "CPU 温度",
        "Temperature",
        (
            "Core (Tctl/Tdie)",
            "CPU Package",
            "CPU (Tctl/Tdie)",
            "Core (Tdie)",
            "CPU Core",
            "Core Average",
            "Core Max",
        ),
    ),
    ("CPU 占用率", "Load", ("CPU Total", "CPU Usage")),
    ("CPU 功耗", "Power", ("CPU Package", "Package", "CPU Package Power", "CPU PPT")),
    (
        "CPU 平均频率",
        "Clock",
        ("Cores (Average)", "CPU Core Average", "Cores (Average Effective)"),
    ),
)
_GPU = (
    ("GPU 温度", "Temperature", ("GPU Core", "GPU Temperature", "GPU")),
    ("GPU 占用率", "Load", ("GPU Core", "GPU Total", "D3D 3D")),
    (
        "GPU 功耗",
        "Power",
        ("GPU Package", "GPU Board Power", "GPU Power", "GPU Total", "GPU Core"),
    ),
    ("GPU 频率", "Clock", ("GPU Core", "GPU Clock")),
    ("显存已用", "Data", ("GPU Memory Used", "D3D Dedicated Memory Used")),
    ("显存温度", "Temperature", ("GPU Memory Junction", "GPU Memory")),
    ("显卡风扇", "Fan", ("GPU Fan", "GPU Fan 1", "GPU Fan #1", "GPU Fan 2")),
)
_RAM = (
    ("内存占用率", "Load", ("Memory", "Physical Memory")),
    ("内存已用", "Data", ("Memory Used", "Physical Memory Used")),
)
_DISK = (
    (
        "硬盘温度",
        "Temperature",
        ("Temperature", "Composite Temperature", "Temperature #1"),
    ),
    ("剩余空间", "Data", ("Free Space",)),
    ("读取速度", "Throughput", ("Read Rate",)),
    ("写入速度", "Throughput", ("Write Rate",)),
)
# Stable IDs in layouts and templates, independent of NIC name and index.
_NET = {
    "Download Speed": ("下载速度", "flowscreen/network/auto/download"),
    "Upload Speed": ("上传速度", "flowscreen/network/auto/upload"),
}
_NET_IDS = {
    name: hashlib.sha256(source.encode()).hexdigest()[:24]
    for name, (_, source) in _NET.items()
}
_legacy_links = {}


@lru_cache(2)
def _rate_rows(device, rx, tx):
    rows = normalize(
        [
            dict(
                id=source,
                device=device,
                group="Network",
                kind="Throughput",
                name=name,
                value=value,
            )
            for (name, (_, source)), value in zip(_NET.items(), (rx, tx))
        ]
    )
    for row in rows.values():
        row.update(category="网络", label=_NET[row["name"]][0])
    return rows


@lru_cache(128)
def _hardware_nic(identifier):
    """Classify the LHM adapter GUID once. No routing or traffic queries."""
    if os.name != "nt":
        return False
    import winreg

    guid = unquote(identifier)
    if not re.fullmatch(r"\{[0-9a-fA-F-]{36}\}", guid):
        return False
    root = r"SYSTEM\CurrentControlSet" + "\\"
    network = r"Control\Network\{4D36E972-E325-11CE-BFC1-08002BE10318}"

    def read(path, field):
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, root + path) as key:
            return winreg.QueryValueEx(key, field)[0]

    try:
        instance = read(network + "\\" + guid + r"\Connection", "PnpInstanceID")
        driver = read("Enum\\" + instance, "Driver")
        path = "Control\\Class\\" + driver
        flags = int(read(path, "Characteristics"))
        # Physical Ethernet or WLAN, excluding virtual and Bluetooth PAN.
        if not flags & 4 or flags & 1 or instance.upper().startswith("BTH"):
            return False
        return int(read(path, "*IfType")) in (6, 71)
    except (OSError, TypeError, ValueError):
        return False


class Traffic:
    """One decision per published sample, shared by both widgets and picker."""

    def __init__(self):
        self.current = None
        self.candidate = None
        self.since = 0
        self.last = None

    def update(self, data, stamp):
        # Compare bytes/s before formatting KiB/s or MiB/s. A missing sample
        # is not zero, and repeated reads of one publication cannot win a switch.
        cards = {}
        names = {}
        for r in data:
            if (
                not isinstance(r, dict)
                or r.get("group") != "Network"
                or r.get("kind") != "Throughput"
            ):
                continue
            uid = r.get("id")
            name = r.get("name")
            value = r.get("value")
            if (
                not isinstance(uid, str)
                or not isinstance(name, str)
                or name not in _NET
                or not isinstance(r.get("device"), str)
            ):
                continue
            if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
                continue
            parts = uid.split("/", 3)
            if len(parts) != 4 or parts[1] != "nic" or not _hardware_nic(parts[2]):
                continue
            card = parts[2]
            names[card] = r["device"][:120]
            cards.setdefault(card, {})[name] = value
        totals = {
            card: sum(rates.values())
            for card, rates in cards.items()
            if len(rates) == 2
        }
        if self.last is not None and not 0 <= stamp - self.last <= 2.5:
            self.candidate = None
        self.last = stamp
        if not totals:
            self.candidate = None
            return _rate_rows("暂无读数", None, None)
        best = max(totals, key=totals.get)
        if self.current not in totals:
            self.current = best
            self.candidate = None
        elif totals[best] <= totals[self.current]:
            self.candidate = None
        elif self.candidate != best:
            self.candidate = best
            self.since = stamp
        elif stamp - self.since >= 2:
            self.current = best
            self.candidate = None
        active = cards[self.current]
        return _rate_rows(
            names[self.current], active["Download Speed"], active["Upload Speed"]
        )


_traffic = Traffic()


_requested = {}
_missing = {}


def demand(group):
    now = time.monotonic()
    if now >= _requested.get(group, 0):
        _requested[group] = now + 0.8
        _signal("." + group)


def widget(uid, readings):
    row = readings.get(uid)
    if uid in _NET_IDS.values() or uid in _legacy_links:
        demand("Network")
    elif row:
        _missing.pop(uid, None)
        group = sensor_group(row["group"])
        if (row["kind"], row["name"].casefold()) not in COMMON.get(group, set()):
            demand("Legacy")
        elif group not in ("Cpu", "Gpu"):
            demand(group)
    else:
        # Saved layouts contain opaque IDs. Discover their device once, then
        # only renew that group. Older versions allowed arbitrary readings.
        now = time.monotonic()
        if len(_missing) > 256:
            _missing.clear()
        first = _missing.setdefault(uid, now)
        age = (now - first) % 60
        if age < 4:
            demand("Picker")
        elif age < 7:
            demand("Legacy")
    if (
        row
        and row["group"] == "Network"
        and row["name"] in _NET_IDS
        and uid not in _NET_IDS.values()
    ):
        _legacy_links[uid] = _NET_IDS[row["name"]]
    return readings.get(_legacy_links.get(uid, uid))


_COOLING = (
    ("CPU 风扇", "Fan", ("CPU Fan", "CPU Fan #1", "CPU_FAN")),
    ("水泵转速", "Fan", ("AIO Pump", "Water Pump", "Pump", "AIO_PUMP")),
    (
        "水温",
        "Temperature",
        ("Liquid Temperature", "Water Temperature", "Coolant Temperature"),
    ),
)


def sensor_group(group):
    if group.startswith("Gpu"):
        return "Gpu"
    if group in ("SuperIO", "Motherboard", "Cooler"):
        return "Cooling"
    return group


# Also compiled into the Windows service, so a new picker alias cannot be
# silently filtered out on the publishing side.
COMMON = {
    group: {(kind, name.casefold()) for _, kind, names in fields for name in names}
    for group, fields in (
        ("Cpu", _CPU),
        ("Gpu", _GPU),
        ("Cooling", _COOLING),
        ("Memory", _RAM),
        ("Storage", _DISK),
    )
}
COMMON["Gpu"].update(
    {("Data", "gpu memory total"), ("Data", "d3d dedicated memory total")}
)
COMMON["Network"] = {("Throughput", name.casefold()) for name in _NET}


def quantity(device, name):
    row = device.get(("Data", name))
    if not row:
        return 0
    return row["value"] * {
        "KiB": 2**10,
        "MiB": 2**20,
        "GiB": 2**30,
        "TiB": 2**40,
    }.get(row["unit"], 1)


def graphics(rows):
    """Use a single adapter for every metric, even on mixed iGPU/dGPU PCs."""
    devices = {}
    for r in rows:
        if r["group"].startswith("Gpu") and r["value"] is not None:
            items = devices.setdefault((r["group"], r["device"]), {})
            items.setdefault((r["kind"], r["name"].casefold()), r)

    def total(dev):
        return quantity(dev, "gpu memory total") or quantity(
            dev, "d3d dedicated memory total"
        )

    def metric(kind, names):
        for name in names:
            row = dev.get((kind, name.casefold()))
            if row is not None:
                return row["value"]

    dev = max(devices.values(), key=lambda v: (total(v), len(v)), default={})
    used = next(
        (
            quantity(dev, n.casefold())
            for n in _GPU[4][2]
            if ("Data", n.casefold()) in dev
        ),
        None,
    )
    temp = metric(*_GPU[0][1:])
    load = metric(*_GPU[1][1:])
    watts = metric(*_GPU[2][1:])
    return dict(
        gpu_temp=round(temp) if temp is not None and 1 <= temp <= 124 else None,
        gpu=load if load is not None and 0 <= load <= 100 else None,
        watts=round(watts) if watts is not None and watts >= 0 else None,
        vram=used / 2**30 if used is not None else None,
        vram_total=round(total(dev) / 2**30) or None,
    )


def essentials(rows):
    """Select useful readings from the currently active devices."""
    devices = {}
    network = []
    for r in rows:
        if r["group"] == "Network":
            if r["id"] in _NET_IDS.values():
                network.append(r)
            continue
        if r["value"] is not None:
            device = devices.setdefault((r["group"], r["device"]), {})
            device.setdefault((r["kind"], r["name"].casefold()), r)

    def choose(device, fields):
        result = []
        for label, kind, names in fields:
            for name in names:
                row = device.get((kind, name.casefold()))
                if row is not None:
                    result.append(dict(row, label=label))
                    break
        return result

    categories = {}
    for (group, name), device in devices.items():
        rank = 0
        if group == "Cpu":
            category, fields = "CPU", _CPU
        elif group.startswith("Gpu"):
            category, fields = "显卡", _GPU
            # Prefer a dedicated card to the integrated GPU without selecting
            # by instantaneous load (which would change the user's selection).
            rank = quantity(device, "gpu memory total") or quantity(
                device, "d3d dedicated memory total"
            )
        elif group == "Memory" and "virtual" not in name.casefold():
            category, fields = "内存", _RAM
        elif group == "Storage":
            category, fields = "硬盘", _DISK
        elif group in ("SuperIO", "Motherboard", "Cooler"):
            category, fields = "散热", _COOLING
        else:
            continue
        selected = choose(device, fields)
        if selected:
            categories.setdefault(category, []).append((rank, selected))

    result = []
    for category in ("CPU", "显卡", "内存", "硬盘", "散热"):
        candidates = categories.get(category, [])
        if category in ("显卡", "内存") and candidates:
            candidates = [max(candidates, key=lambda item: (item[0], len(item[1])))]
        for _, items in candidates:
            result.extend(dict(row, category=category) for row in items)
    result.extend(network)
    return result


def cpu_temperature(rows):
    cpu = []
    for row in rows:
        value = row["value"]
        if row["kind"] != "Temperature" or value is None or not 1 <= value <= 124:
            continue
        group, name = row["group"], row["name"].lower()
        if group == "Cpu":
            rank = (
                0
                if "tctl/tdie" in name
                else 1
                if "package" in name
                else 2
                if "core" in name or "ccd" in name
                else 3
            )
            cpu.append((rank, -value))
    return round(-min(cpu)[1]) if cpu else None


def temperatures():
    rows = snapshot().values()
    return cpu_temperature(rows), graphics(rows)["gpu_temp"]
