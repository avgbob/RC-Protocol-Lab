"""HOPDIAG-NG hardware check: which capture devices are attached, without opening any port.

  py host\\irx4\\hwdiag.py [--out FOLDER]        (or the application's "Hardware check" page)

Reports every serial port the operating system lists, with USB vendor/product IDs, serial number, manufacturer and
product strings, the driver Windows (or Linux) has bound, whether that driver reports a problem, and which HOPDIAG-NG
instrument the device could be. Writes a machine-readable report (hdng-hwdiag/1) into the Collections folder.

Nothing is opened, nothing is sent: firmware identification (listen, then probe) is a separate step that needs the
operator's approval for one named port (host/irx4/identify.py)."""
from __future__ import annotations

import datetime
import json
import os
import platform
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ports as PO  # noqa: E402

FORMAT = "hdng-hwdiag/1"
PS = r"""
$ErrorActionPreference='SilentlyContinue'
Get-CimInstance -ClassName Win32_PnPEntity | Where-Object { ($_.Name -match '\(COM\d+\)') -or ($_.DeviceID -match 'VID_(1EAF|10C4|1A86|0403|0483|0451)') } |
 ForEach-Object { [pscustomobject]@{ name=$_.Name; device_id=$_.DeviceID; manufacturer=$_.Manufacturer; status=$_.Status;
   problem_code=$_.ConfigManagerErrorCode; present=$_.Present; service=$_.Service; pnp_class=$_.PNPClass } } | ConvertTo-Json -Depth 3
"""
PROBLEM = {0: "working", 1: "not configured", 10: "cannot start", 18: "reinstall the drivers", 22: "disabled",
           24: "not present / not installed", 28: "drivers not installed", 31: "driver failed to load",
           43: "device reported a problem", 45: "not connected now"}
DRIVER_HINT = {
    "irx4-or-multi-module": "the MULTI-Module USB driver (installable from Flash Multi); Windows 10/11 usually binds usbser",
    "module-bootloader": "the Maple DFU driver (from Flash Multi) for flashing",
    "sonoff-zbdongle-p-candidate": "the Silicon Labs CP210x driver (Windows usually installs it automatically)",
}


def _windows_devices():
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", PS], capture_output=True,
                             text=True, timeout=60).stdout.strip()
    except (OSError, subprocess.SubprocessError) as e:
        return None, "device list unavailable: %s" % e
    if not out:
        return [], None
    try:
        d = json.loads(out)
    except ValueError as e:
        return None, "device list parse error: %s" % e
    return (d if isinstance(d, list) else [d]), None


def _linux_driver(dev):
    base = os.path.basename(dev)
    p = "/sys/class/tty/%s/device/driver" % base
    return os.path.basename(os.path.realpath(p)) if os.path.exists(p) else None


def run(out_dir=None):
    inv = PO.inventory()
    sysname = platform.system()
    extra, err = ([], None)
    if sysname == "Windows":
        extra, err = _windows_devices()
    rows = []
    for p in inv:
        r = dict(p)
        if sysname == "Windows" and extra:
            m = next((d for d in extra if d.get("name") and "(%s)" % p["port"] in d["name"]), None)
            if m:
                code = m.get("problem_code")
                r.update(driver_service=m.get("service"), driver_status=m.get("status"), problem_code=code,
                         driver_ok=code == 0, problem=PROBLEM.get(code, "code %s" % code), device_id=m.get("device_id"))
        elif sysname == "Linux":
            drv = _linux_driver(p["port"])
            r.update(driver_service=drv, driver_ok=bool(drv))
        r["driver_hint"] = DRIVER_HINT.get(p["candidate"], "")
        r["firmware_state"] = "UNIDENTIFIED"
        rows.append(r)
    # devices Windows knows but that have no COM port (a module in its DFU bootloader, a device without a driver)
    portless = []
    for d in extra or []:
        if not any("(%s)" % r["port"] in (d.get("name") or "") for r in rows):
            import re  # noqa: PLC0415
            m = re.search(r"VID_([0-9A-Fa-f]{4})&PID_([0-9A-Fa-f]{4})", d.get("device_id") or "")
            c = PO.classify(int(m.group(1), 16), int(m.group(2), 16)) if m else PO.classify(None, None)
            code = d.get("problem_code")
            portless.append(dict(c, name=d.get("name"), device_id=d.get("device_id"), driver_service=d.get("service"),
                                 problem_code=code, problem=PROBLEM.get(code, "code %s" % code),
                                 vid_pid=("%s:%s" % (m.group(1), m.group(2))).upper() if m else ""))
    summary = {
        "irx4_candidates": [r["port"] for r in rows if r["candidate"] == "irx4-or-multi-module"],
        "sonoff_candidates": [r["port"] for r in rows if r["candidate"] == "sonoff-zbdongle-p-candidate"],
        "modules_in_bootloader": [d.get("name") for d in portless if d["candidate"] in ("module-bootloader", "stm32-dfu")],
        "driver_problems": [r["port"] for r in rows if r.get("driver_ok") is False] +
                           [d.get("name") for d in portless if d.get("problem_code") not in (0, None)],
    }
    rep = {"format": FORMAT, "utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
           "os": "%s %s" % (sysname, platform.release()), "python": platform.python_version(), "ports_opened": 0,
           "method": "operating-system device list only (pyserial list_ports%s); no port opened, nothing sent" % (
               " + Win32_PnPEntity" if sysname == "Windows" else ""),
           "device_list_error": err, "ports": rows, "devices_without_port": portless, "summary": summary,
           "firmware_identification": "not done: needs the operator's approval for one named port (listen first, "
                                      "then probe with info only if listening identified nothing)"}
    if out_dir:
        d = os.path.join(out_dir, "hardware-checks")
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, "hwdiag-%s.json" % datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))
        with open(p, "x", encoding="utf-8") as f:
            json.dump(rep, f, indent=1)
        rep["saved_to"] = p
    return rep


def default_root():
    try:
        import ctypes.wintypes  # noqa: PLC0415
        buf = ctypes.create_unicode_buffer(260)
        ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf)
        docs = buf.value
    except Exception:  # noqa: BLE001
        docs = os.path.join(os.path.expanduser("~"), "Documents")
    return os.path.join(docs, "HOPDIAG-NG Collections")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=None, help="Collections folder (default: Documents\\HOPDIAG-NG Collections)")
    ap.add_argument("--no-save", action="store_true")
    a = ap.parse_args()
    rep = run(None if a.no_save else (a.out or default_root()))
    for r in rep["ports"]:
        print("%-8s %-10s %-28s %-24s %s" % (r["port"], r["vid_pid"], r["candidate"], (r.get("driver_service") or "")[:24],
                                             r.get("problem") or ""))
    for d in rep["devices_without_port"]:
        print("(no port) %-10s %-28s %s %s" % (d["vid_pid"], d["candidate"], d.get("name"), d.get("problem") or ""))
    print("summary: %s" % json.dumps(rep["summary"]))
    print("no port was opened%s" % ("; report saved to " + rep["saved_to"] if rep.get("saved_to") else ""))
