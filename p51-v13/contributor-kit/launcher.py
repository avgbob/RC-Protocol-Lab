#!/usr/bin/env python3
"""One-terminal, read-only P-51 V13 bench diagnostic launcher (Windows)."""
import hashlib
import json
from pathlib import Path
import sys
import time
from datetime import datetime, timezone
import zipfile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "vendor"))
try:
    import serial
    from serial.tools import list_ports
except ImportError as exc:
    raise SystemExit("Missing bundled serial support. Re-extract the complete kit ZIP.\n" + str(exc))
from diagnostic import Progress

VARIANTS = {
    "configurable": ("P51_CONFIGURABLE_AETR.bin", "RX00-08 select the fixed identity, confirmation and reconnect experiments."),
}


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def check_firmware(variant):
    filename, _ = VARIANTS[variant]
    path = ROOT / "firmware" / filename
    manifest = json.loads((ROOT / "firmware" / f"{variant}.json").read_text(encoding="utf-8"))
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != manifest["sha256"] or data[-24:] != b"multi-x00001b81-01030477":
        raise RuntimeError(f"Firmware integrity check failed: {filename}. Re-extract the kit.")
    return path, digest


def choose_port():
    while True:
        ports = sorted(list_ports.comports(), key=lambda item: item.device)
        print("\nUSB serial ports:")
        for i, port in enumerate(ports, 1):
            print(f"  {i}. {port.device} — {port.description}")
        likely = [p for p in ports if p.vid == 0x1EAF or any(s in p.description.lower() for s in ("maple", "stm32", "multi"))]
        default = (likely[0] if len(likely) == 1 else ports[0] if len(ports) == 1 else None)
        prompt = f"Choose number or COM port; Enter uses {default.device}; R rescans: " if default else "Choose number or COM port; R rescans: "
        answer = input(prompt).strip()
        if answer.lower() == "r":
            continue
        if not answer and default:
            return default.device
        if answer.isdigit() and 1 <= int(answer) <= len(ports):
            return ports[int(answer) - 1].device
        if answer.upper().startswith("COM") and answer[3:].isdigit():
            return answer.upper()
        print("Enter a listed number, COM number, or R to rescan.")


def explain_event(ev):
    name = ev["event"]
    a, b, c = ev["a"], ev["b"], ev["c"]
    if name == "IDENT": return f"Generated/selected identity {a:06X}; CRC {b:02X}; hop bytes {c:08X}."
    if name == "A0_LISTEN": return f"A0 attempt {a}: " + ("no received frame" if b == 255 else f"received payload length {b}") + f"; listen ended {c} us into slot."
    if name == "A0_TX_TIMEOUT": return f"A0 transmit did not complete within {a} us."
    if name == "ACK_EMPTY": return f"Valid empty A0 acknowledgement on attempt {a}."
    if name == "A0_CONTINUE": return f"Stock-inspired extension armed: {a} more A0 packets before A1."
    if name == "A0_POST_ACK": return f"Extra A0 sent; {a - 1} remain after this slot."
    if name == "A1_SEND": return f"A1 confirmation {a} requested."
    if name == "A1_TX_DONE": return f"A1 confirmation {a} completed (poll elapsed {b} us)."
    if name == "A1_TX_TIMEOUT": return f"A1 confirmation {a} did not complete (poll elapsed {b} us)."
    if name == "A1_RX_TIMEOUT": return f"A1 confirmation {a} received no response in the RX window."
    if name == "A1_REPLY": return f"Confirmation response length {a}, raw {ev['raw_hex'] or '(invalid/empty)'}."
    if name == "LOG_OVERFLOW": return f"Diagnostic queue lost {a} records; capture is partial."
    if name == "LOG_METRICS": return f"Maximum event write time observed {a} us; queue depth {b}."
    if name == "FLIGHT_START": return "Firmware entered its operational packet state."
    if name == "OP_REPLY": return f"Operational response length {a}" + (f", status {b:02X}." if a == 1 else ".")
    return name


def capture(variant, port, seconds, rx_number, log_option):
    folder = ROOT / "captures" / datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    folder.mkdir(parents=True)
    progress = Progress(variant, rx_number=rx_number, log_option=log_option)
    meta = {"variant": variant, "rx_number": rx_number, "log_option": log_option,
            "port": port, "started_utc": utc(), "requested_seconds": seconds,
            "firmware_sha256": check_firmware(variant)[1]}
    pending = bytearray()
    raw_offset = 0
    deadline = time.monotonic() + seconds
    last_stage = ""
    try:
        # Opening the port can assert DTR, as in the archived HOPDIAG USB recorder.
        with serial.Serial(port, baudrate=115200, timeout=0.2) as connection, \
             (folder / "usb.raw").open("wb") as raw, \
             (folder / "chunks.jsonl").open("w", encoding="utf-8", newline="\n") as chunks, \
             (folder / "timestamped.txt").open("w", encoding="utf-8", newline="\n") as stamped, \
             (folder / "events.jsonl").open("w", encoding="utf-8", newline="\n") as events:
            action = "Power-cycle the P-51 for operational-only reconnect. Do not start EdgeTX bind." if rx_number in (7, 8) else "Power the P-51 and start EdgeTX bind now."
            print(f"\nUSB reading is ACTIVE on {port} for {seconds} seconds. {action}")
            print("The logger reads continuously while these instructions are displayed. Ctrl+C stops early.")
            while time.monotonic() < deadline:
                chunk = connection.read(256)  # no write() call anywhere in this launcher
                if not chunk:
                    continue
                raw.write(chunk)
                raw.flush()
                chunks.write(json.dumps({"utc": utc(), "offset": raw_offset, "length": len(chunk)}) + "\n")
                chunks.flush()
                raw_offset += len(chunk)
                pending.extend(chunk)
                while b"\n" in pending:
                    line, _, rest = pending.partition(b"\n")
                    pending = bytearray(rest)
                    complete = bytes(line) + b"\n"
                    stamped.write(f"{utc()} {complete.decode('ascii', 'backslashreplace').rstrip()}\n")
                    stamped.flush()
                    ev = progress.feed(complete)
                    if ev:
                        events.write(json.dumps({"host_arrival_utc": utc(), **ev}) + "\n")
                        events.flush()
                        print(f"  {ev['event']}: {explain_event(ev)}")
                        stage = progress.stage()
                        if stage != last_stage and ev["event"] in ("IDENT", "ACK_EMPTY", "A1_SEND", "FLIGHT_START", "OP_REPLY"):
                            print("  Progress:", stage)
                            last_stage = stage
                if len(pending) > 8192:
                    # Preserve the bytes in usb.raw; bound only the line decoder's memory.
                    stamped.write(f"{utc()} [UNTERMINATED {len(pending)}-byte fragment; exact bytes in usb.raw]\n")
                    pending.clear()
    except KeyboardInterrupt:
        print("\nStopped by operator.")
    except (serial.SerialException, OSError) as exc:
        print(f"\nUSB error: {exc}. Partial raw data is retained.")
        meta["usb_error"] = str(exc)
    if pending:
        (folder / "trailing_fragment.bin").write_bytes(pending)
        meta["trailing_fragment_bytes"] = len(pending)
    meta["ended_utc"] = utc()
    meta.update(progress.summary())
    if meta.get("usb_error") or meta.get("trailing_fragment_bytes"):
        meta["integrity"] = "partial"
        meta["stage"] = "USB error or trailing fragment: capture is partial."
    (folder / "summary.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print("\nResult:", meta["stage"])
    print("Recommendation:", progress.recommendation()[1])
    print("Raw data saved to", folder / "usb.raw")
    observations = input("Aircraft LED, beeps, surfaces, throttle (describe briefly; Enter if unknown): ").strip()
    (folder / "aircraft_observations.txt").write_text(observations + "\n", encoding="utf-8")
    return progress.recommendation()[0]


def export_all():
    folders = sorted(p for p in (ROOT / "captures").glob("*") if p.is_dir()) if (ROOT / "captures").exists() else []
    if not folders:
        print("No captures to export yet.")
        return None
    out = ROOT / f"P51-Diagnostic-Export-{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip"
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for folder in folders:
            for file in folder.rglob("*"):
                if file.is_file():
                    archive.write(file, file.relative_to(ROOT))
        for file in sorted((ROOT / "firmware").glob("*.json")):
            archive.write(file, file.relative_to(ROOT))
        archive.writestr("ABOUT.txt", "P-51 V13 diagnostic export. usb.raw files contain the exact unfiltered USB byte stream. Original transmitter stayed off.\n")
    print("Final ZIP:", out)
    return out


def main():
    print("P-51 / V13 guided bench diagnostic — manual EdgeTX flashing, USB read-only logging")
    print("REMOVE PROPELLER OR DISCONNECT MOTORS. Keep the original P-51 transmitter OFF for every test.")
    print("Keep the known-good firmware on the SD card for recovery. No dongle or receive firmware is needed.")
    for variant in VARIANTS:
        check_firmware(variant)
    variant = "configurable"
    while True:
        filename, behavior = VARIANTS[variant]
        print(f"\nSelected: {variant.upper()} — {behavior}")
        print("Firmware:", ROOT / "firmware" / filename)
        print("1. Flash this BIN manually with EdgeTX 'Flash external module' if it is not already installed.")
        print("2. Set external module MULTI / SGF22 / F35 / AETR. Keep throttle low and original transmitter OFF.")
        print("3. Choose RX00-08 and option 0 (logging on) or 1 (logging off) on EdgeTX.")
        print("4. Reconnect module USB; keep motors disconnected. The launcher will read its COM port only.")
        response = input("Press Enter when flashed and ready; Q quits; E exports existing logs: ").strip().lower()
        if response == "q": break
        if response == "e": export_all(); continue
        rx_text = input("EdgeTX receiver number [00-08]: ").strip()
        if not rx_text.isdigit() or not 0 <= int(rx_text) <= 8:
            print("Choose a receiver number from 00 to 08.")
            continue
        log_text = input("EdgeTX option [0=logging on, 1=logging off]: ").strip()
        if log_text not in ("0", "1"):
            print("Choose option 0 or 1.")
            continue
        port = choose_port()
        duration = input("Capture duration in seconds [60]: ").strip()
        seconds = int(duration) if duration.isdigit() and 5 <= int(duration) <= 600 else 60
        capture(variant, port, seconds, int(rx_text), int(log_text))
        while True:
            print("\nR = record another RX/option setting, E = final ZIP export, Q = quit")
            answer = input("Choice: ").strip().lower()
            if answer == "r": break
            if answer == "e":
                export_all()
                return
            elif answer == "q":
                return
    if (ROOT / "captures").exists():
        print("Use E at the prompt to create one final ZIP containing all runs.")


if __name__ == "__main__":
    main()
