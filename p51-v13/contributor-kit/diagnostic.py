"""Parse the P-51 diagnostic USB stream and choose the next isolated experiment."""
from collections import Counter

EVENTS = frozenset(("IDENT", "A0_SEND", "A0_TX_DONE", "A0_LISTEN", "A0_TX_TIMEOUT", "ACK_EMPTY", "A0_POST_ACK",
                    "A1_SEND", "A1_TX_DONE", "A1_TX_TIMEOUT", "A1_REPLY", "A1_RX_TIMEOUT", "A1_ECHO_OK",
                    "A1_ECHO_BAD", "FLIGHT_START", "OP_REPLY", "RECONNECT", "LOG_OVERFLOW", "LOG_METRICS"))
# Events added by the consolidated bench image (claude/p51-diagnostic-corrective-implementation).
CONSOLIDATED_EVENTS = frozenset(("EPOCH", "SESSION", "LOG_TIMING", "LOG_COUNTS", "OFF_TIMING", "OFF_COUNTS",
                                 "A1_TX_LATCHED"))
# Marker lines carry the sequence number of the next ordinary record and do not consume one.
MARKERS = frozenset(("SESSION", "OFF_TIMING", "OFF_COUNTS", "LOG_METRICS", "LOG_TIMING", "LOG_COUNTS"))
STOCK_ID = 0x080014


def parse_line(raw, consolidated=False):
    """Return one validated P event, or (None, reason). Keep raw bytes separately.

    consolidated=True accepts the consolidated image's additional events and treats an OP_REPLY
    of any CRC-valid length (0-32) as a valid, possibly unusual RF observation."""
    try:
        body, check = raw.rstrip(b"\r\n").rsplit(b"*", 1)
        if consolidated:
            body = body.lstrip(b"\n")
        if len(check) != 2 or int(check, 16) != _xor(body):
            return None, "checksum"
        fields = body.decode("ascii").split(",")
        known = EVENTS | CONSOLIDATED_EVENTS if consolidated else EVENTS
        if len(fields) != 8 or fields[0] != "P" or fields[3] not in known:
            return None, "other"
        seq, tick, a, b, c = map(int, (fields[1], fields[2], fields[4], fields[5], fields[6]))
        if not (0 <= seq <= 65535 and 0 <= tick <= 0xFFFFFFFF):
            return None, "format"
        payload = bytes.fromhex(fields[7])
        if len(payload) > 6 or (fields[3] == "A1_REPLY" and a <= 6 and len(payload) != a):
            return None, "format"
        event = fields[3]
        op_lengths = set(range(33)) | {255} if consolidated else (0, 1, 255)
        if consolidated and (event == "A1_TX_LATCHED" and (b > 1 or c not in (600, 15910)) or
                             event == "SESSION" and (len(payload) != 5 or payload[4] > 1) or
                             event == "LOG_COUNTS" and len(payload) != 6 or
                             event == "OFF_COUNTS" and len(payload) != 2):
            return None, "format"
        if (event == "IDENT" and (a > 0xFFFFFF or b > 255) or
                event == "OP_REPLY" and (a not in op_lengths or payload) or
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


class ConsolidatedProgress(Progress):
    """Classifier for the consolidated bench image (SESSION/EPOCH markers, periodic counters,
    passive A1 completion). It separates, and reports separately:

      1. records produced before this capture began   -> SESSION.b backlog (delivered) and SESSION.c
                                                         drops while no host was connected
      2. records belonging to an earlier experiment    -> before the last EPOCH, or discarded at it
                                                         (EPOCH.c); never counted as current evidence
      3. records lost during the active capture        -> sequence gaps, LOG_OVERFLOW, LOG_COUNTS
                                                         dropped/partial increments, a later SESSION
      4. records suppressed by logging-disabled option -> OFF_COUNTS.c
      5. records still queued when capture ended       -> tail_verified False unless the capture ends
                                                         with a LOG_METRICS reporting queue depth 0
      6. records lost to a partial line at disconnect  -> SESSION raw partial count, LOG_COUNTS.c
    Lines before the first SESSION come from an earlier USB session (stale CDC bytes): they are
    counted (stale_lines / earlier_session_records) and excluded, never silently ignored.
    """

    def __init__(self, variant="configurable", rx_number=None, log_option=0):
        super().__init__(variant, rx_number=rx_number, log_option=log_option)
        self.sessions = 0
        self.stale_lines = 0
        self.earlier_session_records = 0
        self.precapture_backlog = 0
        self.precapture_dropped = 0
        self.precapture_partial = 0
        self.backlog_left = 0
        self.gap_allowance = 0
        self.capture_gap_records = 0
        self.session_breaks = 0
        self.logging_resumes = 0
        self.epochs = []                  # (epoch, rx) seen in this capture
        self.prior_epoch_discarded = 0
        self.suppressed_records = 0
        self.unusual_replies = Counter()
        self.crc_fail_replies = 0
        self.a1_latched = {}              # A1 index -> (tx_ds, observation offset us)
        self.counts_first = {}            # window-relative LOG_COUNTS baselines
        self.counts_last = {}
        self.counter_loss = 0
        self.timing = {"service_max_us": 0, "service_p99_us": 0, "late_max_us": 0, "late100": 0, "late25": 0,
                       "usb_bytes": 0, "high_water": 0}
        self.off_windows = []
        self.tail_verified = False
        self.tail_target = None
        self.window = 0

    def _reset_experiment(self):
        self.counts = Counter()
        self.identity = None
        self.reply_lengths = Counter()
        self.confirm_codes = Counter()
        self.echo_failures = 0
        self.a1_latched = {}
        self.unusual_replies = Counter()
        self.crc_fail_replies = 0

    def feed(self, raw):
        event, reason = parse_line(raw, consolidated=True)
        if reason:
            if not self.sessions:
                self.stale_lines += 1
                return None
            self.invalid[reason] += 1
            self.tail_verified = False
            return None
        name, seq = event["event"], event["sequence"]
        if name == "SESSION":
            raw_b = bytes.fromhex(event["raw_hex"])
            partial = (raw_b[0] << 8) | raw_b[1]
            reason = raw_b[4]                     # 0 USB (re)connection, 1 logging re-enabled
            if self.sessions == 0:
                self.precapture_backlog = event["b"]
                self.precapture_dropped = event["c"]
                self.precapture_partial = partial
            elif reason == 0:
                self.session_breaks += 1          # host link dropped during this capture
                self.capture_gap_records += event["c"] + partial
            else:
                self.logging_resumes += 1
            self.sessions += 1
            self.backlog_left = event["b"]
            self.gap_allowance = event["c"] if self.sessions == 1 else 0
            self.last_sequence = (seq - 1) & 0xFFFF
            self.tail_verified = False
            return event
        if not self.sessions:
            self.earlier_session_records += 1
            return None
        if name in ("OFF_TIMING", "OFF_COUNTS"):
            # Logging was re-enabled: records discarded while disabled are intentional suppression,
            # counted in OFF_COUNTS.c, not capture loss. Continuity restarts at the marker.
            self.last_sequence = (seq - 1) & 0xFFFF
            self._marker(event)
            return event
        if name in MARKERS:
            expected = (self.last_sequence + 1) & 0xFFFF
            if seq != expected:
                self._gap((seq - expected) & 0xFFFF)
                self.last_sequence = (seq - 1) & 0xFFFF
            self._marker(event)
            return event
        expected = (self.last_sequence + 1) & 0xFFFF
        if seq != expected:
            self._gap((seq - expected) & 0xFFFF)
        self.last_sequence = seq
        if self.backlog_left:
            self.backlog_left -= 1
        if self.tail_target is not None and seq == self.tail_target:
            self.tail_verified = True
            self.tail_target = None
        if name == "EPOCH":
            self.epochs.append((event["a"], event["b"]))
            self.prior_epoch_discarded += event["c"]      # earlier experiment's undelivered records
            self._reset_experiment()
            self.counts[name] += 1
            return event
        if name == "OP_REPLY" and event["a"] not in (0, 1):
            self.counts[name] += 1
            if event["a"] == 255:
                self.crc_fail_replies += 1
            else:
                self.unusual_replies[event["a"]] += 1
            return event
        if name == "A1_TX_LATCHED":
            self.counts[name] += 1
            self.a1_latched[event["a"]] = (event["b"], event["c"])
            return event
        if name == "LOG_OVERFLOW":
            self.overflow_records += 1
            self.dropped_events += event["a"]
            self.counts[name] += 1
            return event
        self.counts[name] += 1
        if name == "A1_ECHO_BAD":
            self.echo_failures += 1
        if name == "IDENT":
            self.identity = event["a"]
        elif name == "OP_REPLY":
            self.reply_lengths[event["a"]] += 1
        elif name == "A1_REPLY" and event["raw_hex"]:
            self.confirm_codes[int(event["raw_hex"][:2], 16)] += 1
        return event

    def _gap(self, n):
        if self.gap_allowance and n == self.gap_allowance and self.backlog_left == 0:
            self.gap_allowance = 0                 # pre-capture drops while no host was connected
            return
        self.sequence_gaps += 1
        self.capture_gap_records += n

    def _marker(self, ev):
        name = ev["event"]
        if name == "LOG_METRICS":
            # Capture end marker: the b records queued at this instant carry sequence numbers
            # ev.sequence .. ev.sequence+b-1. The tail is verified once all of them have arrived.
            self.tail_verified = ev["b"] == 0
            self.tail_target = None if ev["b"] == 0 else (ev["sequence"] + ev["b"] - 1) & 0xFFFF
            if ev["c"] == 1:
                self.counts["LOG_METRICS_OPTION1"] += 1
        elif name == "LOG_TIMING":
            t = self.timing
            t["service_max_us"] = max(t["service_max_us"], ev["a"])
            t["service_p99_us"] = max(t["service_p99_us"], ev["b"])
            t["late_max_us"] = max(t["late_max_us"], ev["c"])
        elif name == "LOG_COUNTS":
            r = bytes.fromhex(ev["raw_hex"])
            cur = {"usb_bytes": ev["a"], "dropped": ev["b"], "partial": ev["c"], "high_water": r[0],
                   "late100": (r[1] << 8) | r[2], "late25": (r[3] << 8) | r[4]}
            key = self.window
            if key not in self.counts_first:
                self.counts_first[key] = cur
            else:
                prev = self.counts_last[key]
                self.counter_loss += max(0, cur["dropped"] - prev["dropped"]) + max(0, cur["partial"] - prev["partial"])
            self.counts_last[key] = cur
            t = self.timing
            t["high_water"] = max(t["high_water"], cur["high_water"])
            first = self.counts_first[key]
            t["late100"] = max(t["late100"], cur["late100"] - first["late100"])
            t["late25"] = max(t["late25"], cur["late25"] - first["late25"])
            t["usb_bytes"] = max(t["usb_bytes"], cur["usb_bytes"] - first["usb_bytes"])
        elif name == "OFF_TIMING":
            self.off_windows.append({"service_max_us": ev["a"], "service_p99_us": ev["b"], "late_max_us": ev["c"]})
            self.window += 1
        elif name == "OFF_COUNTS":
            r = bytes.fromhex(ev["raw_hex"])
            w = self.off_windows[-1] if self.off_windows else {}
            w.update({"late100": ev["a"], "callbacks": ev["b"], "suppressed": ev["c"], "late25": (r[0] << 8) | r[1]})
            self.suppressed_records += ev["c"]

    @property
    def data_loss(self):
        return bool(self.overflow_records or self.sequence_gaps or self.invalid["checksum"] or
                    self.invalid["format"] or self.invalid["other"] or self.session_breaks or self.counter_loss)

    def a1_completion(self):
        sends = self.counts["A1_SEND"]
        if not sends:
            return {"class": "not_applicable"}
        done = {i for i, (ds, _) in self.a1_latched.items() if ds}
        late_seen = {i for i, (ds, _) in self.a1_latched.items() if not ds}
        polled = self.counts["A1_TX_DONE"]
        observed = len(done) + len(late_seen) + polled
        cls = ("completed" if len(done) + polled == sends else
               "not_completed_by_observation_deadline" if late_seen else
               "partly_unobserved" if observed < sends else "completed")
        return {"class": cls, "a1_send": sends, "latched": len(done), "polled_tx_done": polled,
                "not_latched": sorted(late_seen), "unobserved": max(0, sends - observed),
                "meaning": "transmitter-side TX_DS only; not aircraft reception, acknowledgement or binding"}

    def summary(self):
        out = super().summary()
        integrity = out["integrity"]
        if self.log_option == 1 and not self.sessions and not self.earlier_session_records:
            integrity = "logging_disabled"
        elif not self.sessions:
            integrity = "no_session_marker"
        elif not self.data_loss and integrity == "complete_capture" and not self.tail_verified:
            integrity = "tail_unverified"
        out.update({
            "stream": "consolidated", "integrity": integrity, "sessions": self.sessions,
            "stale_lines_before_session": self.stale_lines, "earlier_session_records": self.earlier_session_records,
            "precapture": {"backlog_delivered": self.precapture_backlog, "dropped_before_connect": self.precapture_dropped,
                           "partial_lost_at_previous_disconnect": self.precapture_partial},
            "earlier_experiments": {"epochs_in_capture": self.epochs, "discarded_at_epoch": self.prior_epoch_discarded},
            "in_capture_loss": {"sequence_gap_records": self.capture_gap_records, "counter_loss": self.counter_loss,
                                "session_breaks": self.session_breaks, "overflow_records": self.overflow_records},
            "suppressed_by_option1": self.suppressed_records, "tail_verified": self.tail_verified,
            "unusual_reply_lengths": dict(self.unusual_replies), "crc_fail_replies": self.crc_fail_replies,
            "a1_tx_completion": self.a1_completion(), "timing": self.timing, "logging_off_windows": self.off_windows,
        })
        return out

    def stage(self):
        base = super().stage()
        c = self.counts
        if (self.data_loss or self.log_option == 1 or self.rx_number in (7, 8) or self.identity is None
                or not c["A1_SEND"] or not c["FLIGHT_START"]):
            return base
        prefix = f"Module identity {self.identity:06X}. "
        comp = self.a1_completion()
        replies = sum(self.reply_lengths.values())
        tx = (f"A1 transmitter-side completion: {comp['latched'] + comp['polled_tx_done']} of {comp['a1_send']} "
              f"({comp['class']}; not latched {comp['not_latched']}, unobserved {comp['unobserved']}). ")
        if comp["class"] != "completed":
            return prefix + tx + "Do not use this run as a negative binding test."
        extra = f" {c['A1_REPLY']} confirmation listen results." if c["A1_REPLY"] else ""
        return prefix + tx + (f"Flight entry recorded; {replies} valid operational replies.{extra} "
                              "TX_DS is not aircraft reception; binding, control and persistence need "
                              "independent observation.")
