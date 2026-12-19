"""Serial-port inventory WITHOUT opening any port.

Lists the operating system's serial ports with their USB identifiers and says, for each, which device it COULD be. A
USB identifier says which USB-serial chip or bootloader is attached, not which firmware runs behind it: a port is
only identified once its firmware has answered, which needs an approved, separate step. In particular a STM32
MULTI-Module port (1EAF:0004) can be running MultiProtocol or HOPDIAG 3.x, both of which can transmit."""
from __future__ import annotations

import os
import sys

# (vid, pid) -> (candidate, what it is, caution)
KNOWN = {
    (0x1EAF, 0x0004): ("irx4-or-multi-module", "STM32duino (Maple) USB serial: the native USB port of a STM32 MULTI-Module "
                       "such as the iRangeX IRX4 Plus, running firmware with USB serial (MultiProtocol, HOPDIAG 3.x or hdng-rx)",
                       "firmware unknown until it answers; MultiProtocol and HOPDIAG 3.x can transmit when the radio drives them"),
    (0x1EAF, 0x0003): ("module-bootloader", "STM32duino (Maple) DFU bootloader: a MULTI-Module in its USB bootloader (flashing mode)",
                       "do not open: a flashing tool uses this"),
    (0x10C4, 0xEA60): ("sonoff-zbdongle-p-candidate", "Silicon Labs CP210x USB-UART: the Sonoff ZBDongle-P uses a CP2102N; many "
                       "other devices use the same chip", "check the label: ZBDongle-P, not -E; firmware unknown until it answers"),
    (0x1A86, 0x55D4): ("usb-serial-ch9102", "WCH CH9102 USB-UART (used by the Sonoff ZBDongle-E, which is not a supported bench)", ""),
    (0x1A86, 0x55D3): ("mpm-v2-module", "WCH CH343 USB-UART: the MPM v2 module's USB-C port (mpm-v2 project)", ""),
    (0x1A86, 0x7523): ("usb-serial-ch340", "WCH CH340 USB-UART adapter", ""),
    (0x0403, 0x6001): ("usb-serial-ftdi", "FTDI FT232 USB-UART adapter", ""),
    (0x0483, 0x5740): ("stm32-vcp", "STMicroelectronics virtual COM port (a STM32 device; some radios use it)", "could be a radio"),
    (0x0483, 0xDF11): ("stm32-dfu", "STM32 system DFU bootloader", "do not open"),
    (0x0451, 0xBEF3): ("ti-xds110", "TI XDS110 debugger (LaunchPad); its first port is the target's UART", ""),
}


def _serial_tools():
    try:
        from serial.tools import list_ports  # noqa: PLC0415
        return list_ports
    except ImportError:
        here = os.path.dirname(os.path.abspath(__file__))
        sys.path.append(os.path.join(here, "..", "third_party", "mpmv2_cb6da60", "lib", "pyserial"))
        from serial.tools import list_ports  # noqa: PLC0415
        return list_ports


def classify(vid, pid):
    if vid is None:
        return {"candidate": "not-usb", "what": "not a USB serial port (or no USB identifier reported)", "caution": ""}
    c = KNOWN.get((vid, pid))
    if c:
        return {"candidate": c[0], "what": c[1], "caution": c[2]}
    return {"candidate": "unknown", "what": "unrecognised USB serial device", "caution": "not used by HOPDIAG-NG"}


def inventory():
    """[{port, vid_pid, serial_number, manufacturer, product, description, hwid, location, candidate, what, caution}],
    from the operating system's device list only. No port is opened."""
    out = []
    for p in _serial_tools().comports():
        e = {"port": p.device, "vid_pid": "%04X:%04X" % (p.vid, p.pid) if p.vid is not None else "",
             "serial_number": p.serial_number or "", "manufacturer": p.manufacturer or "", "product": p.product or "",
             "description": p.description or "", "hwid": p.hwid or "", "location": p.location or "", "opened": False}
        e.update(classify(p.vid, p.pid))
        out.append(e)
    order = {"irx4-or-multi-module": 0, "sonoff-zbdongle-p-candidate": 1, "module-bootloader": 2}
    return sorted(out, key=lambda x: (order.get(x["candidate"], 9), x["port"]))


if __name__ == "__main__":
    import json
    print(json.dumps({"opened_ports": 0, "ports": inventory()}, indent=1))
