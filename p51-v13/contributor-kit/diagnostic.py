"""Parse the P-51 diagnostic USB stream and choose the next isolated experiment."""
from collections import Counter

EVENTS = frozenset(("IDENT", "A0_SEND", "A0_TX_DONE", "A0_LISTEN", "A0_TX_TIMEOUT", "ACK_EMPTY", "A0_POST_ACK",
                    "A1_SEND", "A1_TX_DONE", "A1_TX_TIMEOUT", "A1_REPLY", "A1_RX_TIMEOUT", "A1_ECHO_OK",
                    "A1_ECHO_BAD", "FLIGHT_START", "OP_REPLY", "RECONNECT", "LOG_OVERFLOW", "LOG_METRICS"))
STOCK_ID = 0x080014


def parse_line(raw):
    """Return one validated P event, or (None, reason). Keep raw bytes separately."""
    try:
        body, check = raw.rstrip(b"\r\n").rsplit(b"*", 1)
        if len(check) != 2 or int(check, 16) != _xor(body):
            return None, "checksum"
        fields = body.decode("ascii").split(",")
        if len(fields) != 8 or fields[0] != "P" or fields[3] not in EVENTS:
            return None, "other"
        seq, tick, a, b, c = map(int, (fields[1], fields[2], fields[4], fields[5], fields[6]))
        if not (0 <= seq <= 65535 and 0 <= tick <= 0xFFFFFFFF):
            return None, "format"
        payload = bytes.fromhex(fields[7])
        if len(payload) > 6 or (fields[3] == "A1_REPLY" and a <= 6 and len(payload) != a):
            return None, "format"
        event = fields[3]
        if (event == "IDENT" and (a > 0xFFFFFF or b > 255) or
                event == "OP_REPLY" and (a not in (0, 1, 255) or payload) or
                event == "A1_REPLY" and a not in range(7) and a != 255 or
                event in ("A0_TX_DONE", "A0_TX_TIMEOUT", "A1_TX_DONE", "A1_TX_TIMEOUT") and b > 600):
            return None, "format"
        return {"sequence": seq, "firmware_tick_us": tick, "event": fields[3],
                "a": a, "b": b, "c": c, "raw_hex": payload.hex().upper()}, None
    except (ValueError, UnicodeError):
        return None, "format"


def _xor(data):
    value = 0
    for byte in data:
        value ^= byte
    return value


def encode_event(seq, tick, event, a=0, b=0, c=0, raw=b""):
    """Fixture helper; same XOR line format as the firmware."""
    body = f"P,{seq},{tick},{event},{a},{b},{c},{raw.hex().upper()}".encode("ascii")
    return body + f"*{_xor(body):02X}\n".encode("ascii")


class Progress:
    def __init__(self, variant, rx_number=None, log_option=0):
        self.variant = variant
        self.rx_number = rx_number
        self.log_option = log_option
        self.counts = Counter()
        self.identity = None
        self.reply_lengths = Counter()
        self.confirm_codes = Counter()
        self.last_sequence = None
        self.sequence_gaps = 0
        self.invalid = Counter()
        self.overflow_records = 0
        self.dropped_events = 0
        self.echo_failures = 0

    def feed(self, raw):
        event, reason = parse_line(raw)
        if reason:
            self.invalid[reason] += 1
            return None
        seq = event["sequence"]
        if self.last_sequence is not None and seq != ((self.last_sequence + 1) & 0xFFFF):
            self.sequence_gaps += 1
        self.last_sequence = seq
        name = event["event"]
        self.counts[name] += 1
        if name == "LOG_OVERFLOW":
            self.overflow_records += 1
            self.dropped_events += event["a"]
        if name == "A1_ECHO_BAD":
            self.echo_failures += 1
        if name == "IDENT":
            self.identity = event["a"]
        elif name == "OP_REPLY" and event["a"] in (0, 1):
            self.reply_lengths[event["a"]] += 1
        elif name == "A1_REPLY" and event["raw_hex"]:
            self.confirm_codes[int(event["raw_hex"][:2], 16)] += 1
        return event

    def stage(self):
        c = self.counts
        if self.data_loss:
            return "DATA LOSS DETECTED: capture is partial; inspect raw bytes and repeat before classification."
        if self.log_option == 1:
            if c:
                return "Unexpected diagnostic records while logging was selected off; verify the module option value and firmware."
            return "Logging intentionally disabled; RF behavior is not observable in this capture."
        if self.rx_number in (7, 8):
            if self.identity is None:
                return "No diagnostic data for operational-only reconnect. Check USB and logging option."
            prefix = f"Module identity {self.identity:06X}. "
            expected = 0x090013 if self.rx_number == 7 else STOCK_ID
            if self.identity != expected:
                return prefix + f"Unexpected identity for RX{self.rx_number:02d}; export the run for review."
            if c["A0_SEND"] or c["A0_LISTEN"] or c["ACK_EMPTY"] or c["A1_SEND"]:
                return prefix + "Unexpected bind activity in operational-only reconnect; export the run for review."
            if not c["RECONNECT"] or not c["FLIGHT_START"]:
                return prefix + "Reconnect capture is incomplete; operational entry was not recorded."
            if sum(self.reply_lengths.values()):
                return prefix + f"Operational-only reconnect recorded {sum(self.reply_lengths.values())} valid replies."
            return prefix + "Operational-only reconnect entered flight, with no valid operational reply recorded."
        if self.identity is None:
            return "No valid diagnostic identity yet. Check firmware, USB cable and COM port."
        prefix = f"Module identity {self.identity:06X}. "
        if self.variant == "stock-id" and self.identity != STOCK_ID:
            return prefix + "This is not the STOCK_ID firmware. Check the flashed file before interpreting the run."
        if not c["A0_LISTEN"] and not c["A0_TX_TIMEOUT"]:
            if c["FLIGHT_START"]:
                return prefix + "The module entered flight without a recorded bind exchange. Start a fresh EdgeTX bind."
            return prefix + "No A0 bind attempt recorded. Start EdgeTX bind with the P-51 powered on."
        if not c["ACK_EMPTY"]:
            detail = f"{c['A0_LISTEN']} A0 listen windows; {c['A0_TX_TIMEOUT']} A0 transmit timeouts. "
            if c["FLIGHT_START"]:
                return prefix + detail + "The module entered flight without a valid empty bind ACK. Binding is not established."
            return prefix + detail + "No valid empty ACK was seen. Binding has not reached confirmation."
        if not c["A1_SEND"]:
            return prefix + "An empty A0 ACK was detected, but no A1 confirmation transmission is recorded yet."
        if not c["FLIGHT_START"]:
            return prefix + f"Empty ACK detected; {c['A1_SEND']} A1 confirmations recorded. The module has not entered flight yet."
        exact_v13 = self.variant == "configurable" and self.rx_number in (0, 1, 2, 5)
        if c["A1_TX_TIMEOUT"] or (not exact_v13 and c["A1_TX_DONE"] != c["A1_SEND"]):
            return prefix + (f"Confirmation delivery is unverified: {c['A1_SEND']} requested, "
                             f"{c['A1_TX_DONE']} completed, {c['A1_TX_TIMEOUT']} timed out. "
                             "Do not use this run as a negative binding test.")
        if exact_v13:
            return prefix + (f"V13-style A1 sends recorded ({c['A1_SEND']}); TX completion was deliberately not observed. "
                             f"Flight entry recorded; {sum(self.reply_lengths.values())} valid operational replies. "
                             "Aircraft binding and control still require independent observation.")
        if not sum(self.reply_lengths.values()):
            extra = ""
            if c["A1_REPLY"]:
                extra = f" {c['A1_REPLY']} confirmation listen results recorded."
            return prefix + "Empty ACK and A1 occurred; firmware entered flight, but no valid operational reply was seen." + extra
        return prefix + (f"Empty ACK, A1 and flight start recorded; {sum(self.reply_lengths.values())} valid operational replies. "
                         "The transmitter received RF replies. Aircraft binding and control remain unverified by this log.")

    @property
    def data_loss(self):
        return bool(self.overflow_records or self.sequence_gaps or self.invalid["checksum"] or
                    self.invalid["format"])

    def recommendation(self):
        if self.data_loss:
            return None, "Capture has missing or corrupt diagnostic data. Repeat the same RX setting before interpretation."
        c = self.counts
        if self.rx_number in (7, 8):
            return None, "Export the operational-only reconnect capture with aircraft observations. Do not initiate binding."
        if self.log_option == 1:
            return None, "Logging was intentionally disabled; export the capture and its option setting."
        if self.identity is None or (not c["A0_LISTEN"] and not c["A0_TX_TIMEOUT"]):
            return self.variant, "Repeat this build after checking the COM port and starting a fresh EdgeTX bind."
        if self.variant == "configurable":
            return None, "Export this run with RX number, option, aircraft observations and any separate reconnect attempt."
        if self.variant == "stock-handshake":
            if sum(self.reply_lengths.values()):
                return None, "The stock-inspired bind sequence reached operational replies. Export this run and aircraft observations."
            if not c["ACK_EMPTY"]:
                return "stock-id", "Try STOCK_ID next: this dynamic identity did not receive an empty A0 acknowledgement."
            if c["A1_SEND"]:
                return "confirm-listen", "Try CONFIRM_LISTEN next: A0 was acknowledged and A1 sent, but no operational reply followed. It keeps the generated identity."
            return "stock-handshake", "Repeat the stock-inspired build: ACK appeared but A1 did not start."
        if self.variant == "generated":
            if not c["ACK_EMPTY"]:
                return "stock-id", "Try STOCK_ID next: the receiver did not acknowledge A0 with the generated identity."
            if sum(self.reply_lengths.values()):
                return None, "RF replies are present. Stop firmware experiments and export this run with aircraft observations."
            if c["A1_SEND"]:
                return "confirm-listen", "Try CONFIRM_LISTEN next: A0 was acknowledged and A1 sent; inspect 50/51 replies with the same generated identity."
            return "generated", "Repeat GENERATED: ACK appeared but confirmation did not progress."
        if self.variant == "stock-id":
            if sum(self.reply_lengths.values()):
                return None, "The stock identity produced operational replies. Export the logs and aircraft observations."
            if not c["ACK_EMPTY"]:
                return None, "Stock ID also received no empty ACK. Stop and export both logs; identity alone did not solve acquisition."
            return None, "Stock ID reached confirmation without operational replies. Stop and export; do not combine further changes automatically."
        return None, "Export the confirmation probe and prior run together. This build used the generated identity."

    def summary(self):
        next_variant, why = self.recommendation()
        return {"variant": self.variant, "identity_hex": None if self.identity is None else f"{self.identity:06X}",
                "events": dict(self.counts), "operational_reply_lengths": dict(self.reply_lengths),
                "confirmation_response_codes": {f"{k:02X}": v for k, v in self.confirm_codes.items()},
                "invalid_lines": dict(self.invalid), "sequence_gaps": self.sequence_gaps,
                "overflow_records": self.overflow_records, "dropped_events": self.dropped_events,
                "echo_failures": self.echo_failures, "data_loss": self.data_loss,
                "integrity": ("corrupt_or_overflow" if self.data_loss else
                              "unexpected_logging_while_disabled" if self.log_option == 1 and self.counts else
                              "logging_disabled" if self.log_option == 1 else
                              "no_diagnostic_data" if not self.counts else
                              "incomplete_evidence" if self.identity is None or not self.counts["FLIGHT_START"] else
                              "complete_capture"),
                "a1_tx_completion": ("deliberately_unobserved" if self.variant == "configurable" and self.rx_number in (0, 1, 2, 5) else
                                     "timeout_or_incomplete" if self.counts["A1_TX_TIMEOUT"] or self.counts["A1_TX_DONE"] < self.counts["A1_SEND"] else
                                     "observed_tx_ds" if self.counts["A1_SEND"] else "not_applicable"),
                "aircraft_binding": "not_determined_by_usb_log",
                "stage": self.stage(), "recommended_next": next_variant, "recommendation": why}
