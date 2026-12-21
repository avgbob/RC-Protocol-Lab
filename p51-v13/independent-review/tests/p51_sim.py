"""Independent behavioural model of the P51 diagnostic at RC-Protocol-Lab 76d1f7c.

This is a line-by-line Python port of the parts of the pinned source that decide
radio state, event production, USB service and host classification:

  * XN297_EMU.ino   XN297_SetTxRxMode (164-224), XN297_SendPayload (242-259),
                    XN297_IsPacketSent (454-465), XN297_IsRX (360-381)
  * Pins.h          NRF_CE_on / NRF_CE_off are empty on STM32 (254-255): CE is
                    never driven, so the model keeps CE permanently active.
  * SGF22_nrf24l01.ino  p51_record (70-84), p51_service (88-139),
                    F35_send_bind / F35_send_control / F35_start_flight,
                    F35_init (574-599) and F35_callback (601-792), diagnostic
                    build (P51_DIAG_USB) and, for comparison, V13 0030585a.
  * Multiprotocol.ino   loop() wait section (763-824) including the two-call
                    service gate at 802-813 and the outer Update_All loop.
  * contributor-kit/diagnostic.py   Progress is imported from the pinned
                    checkout, not re-implemented.

Everything that the source does not determine is an explicit, named
parameter (callback CPU cost, Update_All cost, snprintf cost, USB host drain
rate, radio launch-to-TX_DS time, aircraft behaviour). Defaults come from the
repository's own measurements where they exist (F35_TIMING_CALIBRATION_20261217:
launch ~180 us after SEND entry, launch to TX_DS ~320 us, reply RX_DR ~930 us
after SEND entry) and are otherwise marked ASSUMED. None of them is an MCU
cycle measurement.
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

P51_ROOT = Path(os.environ.get("P51_ROOT", "/home/claude/src/lab/p51-v13"))
sys.path.insert(0, str(P51_ROOT / "contributor-kit"))
import diagnostic  # noqa: E402  (pinned recorder, imported unchanged)

# ---------------------------------------------------------------- constants (SGF22_nrf24l01.ino 157-171)
BIND_PERIOD = 15910
DATA_PERIOD = 3970
A1_COUNT = 14
FIRST_POLL = 125
POLL = 25
FLIGHT_FIRST_POLL = 520
FLIGHT_POLL = 95
TX_TIMEOUT = 600
RX_WINDOW = 700

CONFIG, STATUS, RF_CH, RF_SETUP = 0x00, 0x07, 0x05, 0x06
PWR_UP, PRIM_RX = 0x02, 0x01
RX_DR, TX_DS, MAX_RT = 0x40, 0x20, 0x10
TX_EN, RX_EN, TXRX_OFF = "TX_EN", "RX_EN", "TXRX_OFF"

# p51_configs, SGF22_nrf24l01.ino 27-37: (high, low, a1_count, listen, stock_grid, reconnect)
P51_CONFIGS = [
    (0x08, 0x14, 14, False, False, False),
    (0x09, 0x13, 14, False, False, False),
    (0x09, 0x13, 28, False, False, False),
    (0x09, 0x13, 28, True, False, False),
    (0x09, 0x13, 28, True, True, False),
    (0x41, 0x0F, 14, False, False, False),
    (0x41, 0x0F, 28, True, True, False),
    (0x09, 0x13, 0, False, False, True),
    (0x08, 0x14, 0, False, False, True),
]
EVENT_NAMES = ["IDENT", "A0_SEND", "A0_TX_DONE", "A0_TX_TIMEOUT", "A0_LISTEN", "ACK_EMPTY", "A1_SEND",
               "A1_TX_DONE", "A1_TX_TIMEOUT", "A1_REPLY", "A1_RX_TIMEOUT", "A1_ECHO_OK", "A1_ECHO_BAD",
               "FLIGHT_START", "OP_REPLY", "LOG_OVERFLOW", "LOG_METRICS", "A0_POST_ACK", "RECONNECT"]


def crc8(data):
    c = 0
    for b in data:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ 0x07) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c


def hops_for(high, low):
    """F35_set_hops (SGF22 L507-521 region): row = sum % 5, order = sum & 3."""
    table = [[0x0C, 0x2A, 0x1B, 0x39], [0x0F, 0x2D, 0x1E, 0x3D], [0x12, 0x31, 0x21, 0x41],
             [0x15, 0x34, 0x24, 0x44], [0x18, 0x37, 0x27, 0x47]]
    order = [[0, 1, 2, 3], [0, 3, 1, 2], [0, 2, 1, 3], [0, 3, 2, 1]]
    s = (high + 0 + low) & 0xFF
    row = table[s % 5]
    return [row[i] for i in order[s & 3]]


# ---------------------------------------------------------------- radio
@dataclass
class Op:
    t: float
    what: str
    config_before: int
    config_after: int
    status_after: int
    note: str = ""


class Radio:
    """nRF24-compatible register model with CE hard-wired active (Pins.h 254-255).

    Physical behaviour that the source cannot tell us is parameterised:
      launch_to_txds  time from SEND callback entry (when the model performs
                      the payload write) to TX_DS: launch ~180 us after entry
                      plus ~320 us launch-to-TX_DS, i.e. the measured W500-509
                      completion edge (calibration report 5.3-5.4).
      prx_to_ptx_transmits  whether writing CONFIG PRX->PTX while CE stays
                      active (no power-down in between) starts a transmission
                      when a payload is loaded. Unknown on the installed radio;
                      V13 and the pinned diagnostic never exercise it.
    """

    def __init__(self, clock, launch_to_txds=500.0, prx_to_ptx_transmits=True):
        self.clock = clock
        self.config = 0x0E  # NRF24L01_Initialize -> NRF24L01_SetTxRxMode(TX_EN)
        self.status = 0x0E
        self.txfifo = 0
        self.rx_pending = []   # (visible_time, payload_len)
        self.tx_done_at = None
        self.launch_to_txds = launch_to_txds
        self.prx_to_ptx_transmits = prx_to_ptx_transmits
        self.ops: list[Op] = []
        self.rx_since = None
        self.came_from_prx = False
        self.tx_log = []        # (start_time, kind, cold_start, start_state)
        self.state_before_payload = None
        self.channel = None
        self.missed_frames = 0
        self.rx_len = 255

    def _upd(self):
        t = self.clock()
        if self.tx_done_at is not None and t >= self.tx_done_at:
            self.status |= TX_DS
            self.txfifo = 0
            self.tx_done_at = None
        for vis, n in list(self.rx_pending):
            if t >= vis:
                self.rx_pending.remove((vis, n))
                # Frame is received only if PRX was entered >=130 us before a ~140 us frame began.
                if self.rx_since is not None and self.rx_since <= vis - 270.0:
                    self.status |= RX_DR
                    self.rx_len = n
                else:
                    self.missed_frames += 1

    def _op(self, what, before, note=""):
        self.ops.append(Op(self.clock(), what, before, self.config, self.status, note))

    def write(self, reg, val, note=""):
        self._upd()
        before = self.config
        if reg == STATUS:
            self.status &= ~(val & 0x70)
        elif reg == CONFIG:
            if (before & PRIM_RX) and (before & PWR_UP) and not (val & PRIM_RX) and (val & PWR_UP):
                self.came_from_prx = True
            elif not (val & PWR_UP):
                self.came_from_prx = False
            self.config = val
            if (val & PWR_UP) and (val & PRIM_RX):
                self.rx_since = self.clock()
            else:
                self.rx_since = None
        elif reg == RF_CH:
            self.channel = val
        self._op(f"W {reg:02X}={val:02X}", before, note)

    def flush_tx(self):
        self._upd(); before = self.config
        self.txfifo = 0; self.tx_done_at = None
        self._op("FLUSH_TX", before)

    def flush_rx(self):
        self._upd(); before = self.config
        self._op("FLUSH_RX", before)

    def write_payload(self, kind):
        self._upd(); before = self.config
        self.txfifo = 1
        transmits = (self.config & PWR_UP) and not (self.config & PRIM_RX)
        if transmits and self.came_from_prx and not self.prx_to_ptx_transmits:
            transmits = False
        if transmits:
            self.tx_done_at = self.clock() + self.launch_to_txds
            self.tx_log.append((self.clock(), kind, self.state_before_payload))
        self._op(f"W_TX_PAYLOAD {kind}", before, "transmit" if transmits else "NOT transmitted")

    def read_status(self):
        self._upd(); before = self.config
        self._op("R STATUS", before)
        return self.status

    def deliver(self, delay_us, length):
        """Aircraft frame whose RX_DR becomes visible delay_us from now, if listening in time."""
        self.rx_pending.append((self.clock() + delay_us, length))

    def listening_since(self):
        return self.rx_since


# ---------------------------------------------------------------- XN297_EMU port (nRF branch)
class XN297:
    def __init__(self, radio: Radio):
        self.r = radio
        self.cur_mode = TXRX_OFF  # static enum TXRX_State cur_mode=TXRX_OFF (L166)

    def set_txrx_mode(self, mode):  # L164-197
        r = self.r
        r.write(STATUS, RX_DR | TX_DS | MAX_RT, "reset flags")
        if mode == TXRX_OFF:
            r.write(CONFIG, 0, "PowerDown")
            # NRF_CE_off: empty macro on STM32
            return                       # note: cur_mode NOT updated (early return)
        # NRF_CE_off: empty
        if mode == TX_EN:
            r.flush_tx()
            r.write(CONFIG, PWR_UP, "TX")
        else:
            r.flush_rx()
            r.write(CONFIG, PWR_UP | PRIM_RX, "RX")
        if mode != self.cur_mode:
            # delayMicroseconds(130) is commented out in the source
            self.cur_mode = mode
        # NRF_CE_on: empty

    def send_payload(self, kind):  # L242-250
        self.r.write(STATUS, 0x70)
        self.r.flush_tx()
        self.r.state_before_payload = self.r.config
        self.r.write_payload(kind)

    def is_packet_sent(self):  # L454-460
        return bool(self.r.read_status() & TX_DS)

    def is_rx(self):  # L360-364
        return bool(self.r.read_status() & RX_DR)


# ---------------------------------------------------------------- logger port (SGF22 L57-139)
class Logger:
    def __init__(self, clock, option=0, record_cost=3.0, discard_on_disconnect=True):
        self.clock = clock
        self.discard_on_disconnect = discard_on_disconnect  # False = bcb056c 'if(!Serial) return;'
        self.option = option
        self.records = [None] * 64
        self.head = self.tail = 0
        self.seq = 0
        self.log_max_us = 0
        self.dropped = 0
        self.line = b""
        self.line_len = self.line_pos = 0
        self.last_metrics = 0
        self.record_cost = record_cost
        self.produced = []          # every seq handed out, with event name (ground truth)
        self.discarded_inflight = []  # seqs dequeued and never completely sent
        self.inflight_seq = None

    def recording(self):
        return self.option != 1

    def record(self, event, a, b, c, raw=b""):  # L70-84
        if not self.recording():
            return 0.0
        start = int(self.clock()) & 0xFFFFFFFF
        seq = self.seq
        self.seq = (self.seq + 1) & 0xFFFF
        self.produced.append((seq, EVENT_NAMES[event] if isinstance(event, int) else event))
        nxt = (self.head + 1) & 63
        if nxt == self.tail:
            self.dropped += 1
            return self.record_cost
        self.records[self.head] = (start, seq, event, a & 0xFFFFFFFF, b & 0xFFFFFFFF, c & 0xFFFFFFFF, bytes(raw[:6]))
        self.head = nxt
        self.log_max_us = max(self.log_max_us, int(self.record_cost))
        return self.record_cost

    def format(self, r):  # L119-132
        tick, seq, event, a, b, c, raw = r
        name = EVENT_NAMES[event] if isinstance(event, int) else event
        s = f"P,{seq},{tick},{name},{a},{b},{c},".encode()
        n = len(s)
        if n >= 112 - 20:
            return None
        s += raw.hex().upper().encode()
        x = 0
        for ch in s:
            x ^= ch
        return s + b"*" + f"{x:02X}".encode() + b"\n"

    def service(self, serial_ok, usb):  # L88-139; returns (cost_class, formatted)
        if not serial_ok and not self.discard_on_disconnect:
            return "idle"
        if not serial_ok:
            if self.line_len and self.inflight_seq is not None:
                self.discarded_inflight.append(self.inflight_seq)
            self.dropped += (self.head - self.tail) & 63
            self.tail = self.head
            self.line_len = self.line_pos = 0
            self.inflight_seq = None
            return "discard"
        formatted = False
        if not self.line_len:
            now = int(self.clock()) & 0xFFFFFFFF
            if self.tail != self.head:
                r = self.records[self.tail]
                self.tail = (self.tail + 1) & 63
            elif self.dropped:
                r = (now, self.seq, "LOG_OVERFLOW", self.dropped, self.log_max_us, 0, b"")
                self.produced.append((self.seq, "LOG_OVERFLOW"))
                self.seq = (self.seq + 1) & 0xFFFF
                self.dropped = 0
            elif self.recording() and ((now - self.last_metrics) & 0xFFFFFFFF) >= 1_000_000:
                self.last_metrics = now
                r = (now, self.seq, "LOG_METRICS", self.log_max_us, (self.head - self.tail) & 63, self.option, b"")
                self.produced.append((self.seq, "LOG_METRICS"))
                self.seq = (self.seq + 1) & 0xFFFF
            else:
                return "idle"
            line = self.format(r)
            if line is None:
                return "format_overflow"
            self.line = line
            self.line_len = len(line)
            self.line_pos = 0
            self.inflight_seq = r[1]
            formatted = True
        remain = self.line_len - self.line_pos
        chunk = min(remain, 64)
        sent = usb.tx(self.line[self.line_pos:self.line_pos + chunk])
        self.line_pos += min(sent, chunk)
        if self.line_pos == self.line_len:
            self.line_len = self.line_pos = 0
            self.inflight_seq = None
        return "format+copy" if formatted else "copy"


class CDC:
    """usb_cdcacm_tx semantics as quoted in LOGGER_REVIEW_CHECKPOINT.md: copy up to the
    free space of a 256-byte ring (255 usable), return the count, never wait."""

    def __init__(self, cap=255):
        self.buf = bytearray()
        self.cap = cap

    def tx(self, data):
        n = min(len(data), self.cap - len(self.buf))
        self.buf += data[:n]
        return n


# ---------------------------------------------------------------- aircraft
@dataclass
class Aircraft:
    """Bench aircraft model. Only decides whether a reply exists; the radio model
    decides whether the transmitter is listening when it arrives."""
    powered_from: float = 0.0
    ack_after_a0: int = 3          # ACK the n-th A0 heard after power-on
    reply_prob: float = 1.0        # operational status reply probability
    bound_identity: int | None = None
    confirm_from_a1: int = 6       # first A1 index answered with 0x51 (stock P-51 trace: index 6-7)
    a0_heard: int = 0
    requires_cold_a1: bool = False  # hypothesis H6 switch (not a claim)
    reply_offset_vis: float = 932.0  # SEND entry -> RX_DR visible (calibration 5.8: 930-940 us)


# ---------------------------------------------------------------- firmware (callback ports)
class Firmware:
    def __init__(self, sim, variant="diag", rx_num=0, bind=True):
        self.sim = sim
        self.variant = variant      # "diag" (76d1f7c), "v13" (0030585a), "diag80" (80a675f A1 branch), "passive" (proposal)
        self.rx_num = rx_num
        self.cfg = P51_CONFIGS[rx_num] if rx_num < len(P51_CONFIGS) else P51_CONFIGS[0]
        if variant == "v13":
            self.cfg = (0x08, 0x14, 14, False, False, False)
        self.x = XN297(sim.radio)
        self.log = sim.logger.record if variant != "v13" else (lambda *a, **k: 0.0)
        self.bind_in_progress = bind
        self.state = None
        self.elapsed = 0
        self.bind_counter = 0
        self.a0_sent = 0
        self.post_ack = 0
        self.packet_count = 0
        self.bind_done = False
        self.a1_index = 0
        self.passive_a1_evidence = []
        self.pending_passive = None
        self.radio_events = []
        self.tx_prestate = []
        self.ctrl_sent = 0
        high, low = self.cfg[0], self.cfg[1]
        self.identity = (high << 16) | low
        self.hops = hops_for(high, low)

    # F35_send_bind L244-250
    def send_bind(self, kind):
        self.tx_prestate.append((kind, self.a1_index if kind == "A1" else self.a0_sent + 1, self.sim.radio.config))
        self.x.set_txrx_mode(TX_EN)
        self.x.send_payload(kind)
        self.sim.on_tx(kind, self)

    def send_control(self):  # L277-287
        if not (self.packet_count & 1):
            self.sim.radio.write(RF_CH, self.hops[(self.packet_count >> 1) & 3])
        self.tx_prestate.append(("CTRL", self.ctrl_sent, self.sim.radio.config))
        self.ctrl_sent += 1
        self.x.set_txrx_mode(TX_EN)
        self.x.send_payload("CTRL")
        self.sim.on_tx("CTRL", self)
        self.packet_count = (self.packet_count + 1) % 120

    def start_flight(self):  # L328-342
        self.log("FLIGHT_START", self.cfg[0], self.cfg[1], self.packet_count)
        self.bind_done = True
        self.sim.radio.write(0x03, 0x03, "SETUP_AW (SetTXAddr)")
        self.sim.radio._op("W TX_ADDR x5", self.sim.radio.config)
        self.sim.radio._op("W RX_ADDR_P0 x5", self.sim.radio.config)
        self.sim.radio.write(0x11, 5, "RX_PW_P0 (SetRXAddr)")
        self.packet_count = 0
        self.state = "FLIGHT_SEND"
        self.elapsed = 0

    def init(self):  # F35_init L574-599
        self.a0_sent = 0
        self.post_ack = 0
        self.sim.radio.write(RF_CH, 28, "bind channel")
        self.log("IDENT", self.identity, 0x8F, 0)
        if self.variant != "v13" and self.cfg[5]:
            self.log("RECONNECT", self.rx_num, 0, 0)
            self.start_flight()
            return
        if not self.bind_in_progress:
            self.start_flight()
            return
        self.state = "ACQUIRE_SEND_A0"
        self.bind_counter = 0xFFFF

    def callback(self):  # F35_callback L601-792; returns delay in us
        cfg = self.cfg
        st = self.state
        diag = self.variant != "v13"
        if st in ("ACQUIRE_SEND_A0", "ACQUIRE_WAIT_TX", "ACQUIRE_LISTEN") and self.bind_counter != 0xFFFF:
            self.x.set_txrx_mode(TXRX_OFF)
            if self.bind_counter <= 1:
                self.bind_counter = 0
                self.start_flight()
            else:
                self.bind_counter -= 1
            return BIND_PERIOD
        if st == "ACQUIRE_SEND_A0":
            self.log("A0_SEND", self.a0_sent + 1, 0, 0)
            self.send_bind("A0")
            self.a0_sent += 1
            self.elapsed = FIRST_POLL
            self.state = "ACQUIRE_WAIT_TX"
            return FIRST_POLL
        if st in ("ACQUIRE_WAIT_TX", "FLIGHT_WAIT_TX"):
            acquiring = st == "ACQUIRE_WAIT_TX"
            if not self.x.is_packet_sent():
                if self.elapsed < TX_TIMEOUT:
                    poll = POLL if acquiring else FLIGHT_POLL
                    if not acquiring and poll > TX_TIMEOUT - self.elapsed:
                        poll = TX_TIMEOUT - self.elapsed
                    self.elapsed += poll
                    return poll
                self.state = "ACQUIRE_SEND_A0" if acquiring else "FLIGHT_SEND"
                if acquiring:
                    self.log("A0_TX_TIMEOUT", self.a0_sent, self.elapsed, 0)
                return (BIND_PERIOD if acquiring else DATA_PERIOD) - self.elapsed
            if acquiring:
                self.log("A0_TX_DONE", self.a0_sent, self.elapsed, 0)
            self.x.set_txrx_mode(RX_EN)
            self.elapsed += RX_WINDOW
            self.state = "ACQUIRE_LISTEN" if acquiring else "FLIGHT_LISTEN"
            return RX_WINDOW
        if st == "ACQUIRE_LISTEN":
            rx = self.x.is_rx()
            ln = 255
            ack = False
            if rx:
                ln = self.sim.radio.rx_len
                ack = ln == 0
            self.x.set_txrx_mode(TXRX_OFF)
            if diag:
                self.log("A0_LISTEN", self.a0_sent, ln if rx else 255, self.elapsed)
                if self.post_ack:
                    self.log("A0_POST_ACK", 3 - self.post_ack, ln if rx else 255, 0)
                    self.post_ack -= 1
                    if self.post_ack == 0:
                        self.state = "CONFIRM_A1"
                        self.bind_counter = cfg[2]
                    else:
                        self.state = "ACQUIRE_SEND_A0"
                    return POLL if self.elapsed >= BIND_PERIOD else BIND_PERIOD - self.elapsed
            if ack:
                self.log("ACK_EMPTY", self.a0_sent, self.elapsed, 0)
                if diag and cfg[4]:
                    self.post_ack = 2
                    self.state = "ACQUIRE_SEND_A0"
                    return POLL if self.elapsed >= BIND_PERIOD else BIND_PERIOD - self.elapsed
                self.state = "CONFIRM_A1"
                self.bind_counter = cfg[2] if diag else A1_COUNT
                return 100
            self.state = "ACQUIRE_SEND_A0"
            return POLL if self.elapsed >= BIND_PERIOD else BIND_PERIOD - self.elapsed
        if st == "CONFIRM_A1":
            if self.variant == "passive" and self.pending_passive is not None:
                # Proposal: one read-only STATUS access before F35_send_bind clears it.
                self.passive_a1_evidence.append((self.pending_passive, bool(self.sim.radio.read_status() & TX_DS)))
            self.a1_index = cfg[2] - self.bind_counter + 1
            self.log("A1_SEND", self.a1_index, self.bind_counter, 0)
            self.send_bind("A1")
            exact = self.variant in ("v13", "passive") or (
                self.variant == "diag80" and not cfg[3] and not cfg[4])
            if exact:
                self.bind_counter -= 1
                if self.variant == "passive":
                    self.pending_passive = self.a1_index
                if self.bind_counter == 0:
                    self.start_flight()
                return BIND_PERIOD
            self.bind_counter -= 1
            self.elapsed = FIRST_POLL
            self.state = "CONFIRM_WAIT_TX"
            return FIRST_POLL
        if st == "CONFIRM_WAIT_TX":
            if not self.x.is_packet_sent():
                if self.elapsed < TX_TIMEOUT:
                    self.elapsed += POLL
                    return POLL
                self.log("A1_TX_TIMEOUT", cfg[2] - self.bind_counter, self.elapsed, 0)
                if self.variant != "oldlisten":
                    self.x.set_txrx_mode(TXRX_OFF)
            else:
                self.log("A1_TX_DONE", cfg[2] - self.bind_counter, self.elapsed, 0)
                if cfg[3]:
                    self.x.set_txrx_mode(RX_EN)
                    self.elapsed += RX_WINDOW
                    self.state = "CONFIRM_LISTEN"
                    return RX_WINDOW
                self.x.set_txrx_mode(TXRX_OFF)
            if not self.bind_counter:
                self.start_flight()
            else:
                self.state = "CONFIRM_A1"
            return BIND_PERIOD - self.elapsed
        if st == "CONFIRM_LISTEN":
            rx = self.x.is_rx()
            if self.variant != "oldlisten":   # 'oldlisten' = hypothetical image: no power-down in confirmation
                self.x.set_txrx_mode(TXRX_OFF)
            if rx:
                n = self.sim.radio.rx_len
                raw = bytes([0x51, 0, 0, self.cfg[0], 0, self.cfg[1]])[:n]
                self.log("A1_REPLY", n, cfg[2] - self.bind_counter, 0, raw)
                if n == 6:
                    self.log("A1_ECHO_OK", 0x51, cfg[2] - self.bind_counter, 0)
            else:
                self.log("A1_RX_TIMEOUT", cfg[2] - self.bind_counter, self.elapsed, 0)
            if not self.bind_counter:
                self.start_flight()
            else:
                self.state = "CONFIRM_A1"
            return BIND_PERIOD - self.elapsed
        if st == "FLIGHT_SEND":
            if self.variant == "passive" and self.pending_passive is not None:
                self.passive_a1_evidence.append((self.pending_passive, bool(self.sim.radio.read_status() & TX_DS)))
                self.pending_passive = None
            self.send_control()
            self.elapsed = FLIGHT_FIRST_POLL
            self.state = "FLIGHT_WAIT_TX"
            return FLIGHT_FIRST_POLL
        if st == "FLIGHT_LISTEN":
            if self.x.is_rx():
                self.log("OP_REPLY", 1, 0xD0, self.packet_count)
            self.x.set_txrx_mode(TXRX_OFF)
            self.state = "FLIGHT_SEND"
            return POLL if self.elapsed >= DATA_PERIOD else DATA_PERIOD - self.elapsed
        return DATA_PERIOD

    def end_bind(self):
        if self.bind_counter > 2:
            self.bind_counter = 2


# ---------------------------------------------------------------- whole-system simulation
@dataclass
class Costs:
    """CPU costs in us. ASSUMED unless noted; none is an MCU measurement."""
    send: float = 180.0      # SEND entry -> end of payload write: measured 175-189 us (calibration 5.3)
    poll: float = 4.0
    listen: float = 30.0
    update_all: float = 25.0
    fmt: float = 120.0       # snprintf + checksum, ASSUMED (unmeasured; checkpoint target <=500 incl. copy)
    copy: float = 8.0        # usb_cdcacm_tx + direct vcomDataTxCb, ASSUMED
    idle_service: float = 2.0
    usb_isr: float = 0.0     # per 64-byte endpoint completion, charged to whatever runs, ASSUMED 0 by default
    update_all_max: float = 0.0   # >update_all: draw each Update_All cost uniformly (seeded) to vary phase
    seed: int = 1


@dataclass
class Host:
    """Launcher capture loop (launcher.py capture(), lines 'while time.monotonic() < deadline')."""
    rate_Bps: float = 200_000.0   # ASSUMED host drain capability of the CDC IN endpoint
    connections: list = field(default_factory=lambda: [(0.0, float("inf"))])  # port open (DTR) windows
    stall: list = field(default_factory=list)   # [(t0, t1)] port open but host not reading


class Sim:
    def __init__(self, variant="diag", rx_num=0, bind=True, option=0, costs=None, host=None,
                 aircraft=None, launch_to_txds=500.0, prx_to_ptx_transmits=True,
                 bind_start=None, track_calls=False, discard_on_disconnect=True):
        self.now = 0.0
        self.costs = costs or Costs()
        self.host = host or Host()
        self.aircraft = aircraft or Aircraft()
        self.radio = Radio(lambda: self.now, launch_to_txds, prx_to_ptx_transmits)
        self.logger = Logger(lambda: self.now, option, discard_on_disconnect=discard_on_disconnect)
        self.cdc = CDC()
        self.fw = Firmware(self, variant, rx_num, bind)
        self.lateness = []
        self.service_overruns = []
        self.service_calls_per_gap = []
        self.max_service_cost = 0.0
        self.host_bytes = bytearray()
        self.captures = {}
        import random
        self.rng = random.Random(self.costs.seed)
        self.host_last_read = 0.0
        self.capture = None
        self.track_calls = track_calls
        self.bind_start = bind_start

    # -- host side
    def connection_index(self, t):
        for i, (a, b) in enumerate(self.host.connections):
            if a <= t < b:
                return i
        return None

    def serial_ok(self):
        return self.connection_index(self.now) is not None

    def advance_host(self, t):
        """Endpoint drain into the open capture (each connection is one launcher capture)."""
        if t <= self.host_last_read:
            return
        dt = t - self.host_last_read
        i = self.connection_index(t)
        if i is not None and not any(a <= t < b for a, b in self.host.stall):
            # ERRATUM (2026-12-21): the review version truncated dt*rate to an integer on every call,
            # discarding fractional credit; frequent small dt made the host appear far slower than
            # rate_Bps (E3 "losses below ~16 kB/s"). Credit now accumulates.
            self.credit = getattr(self, "credit", 0.0) + dt * self.host.rate_Bps / 1e6
            n = min(len(self.cdc.buf), int(self.credit))
            self.credit -= n
            if not self.cdc.buf:
                self.credit = 0.0
            if n:
                chunk = bytes(self.cdc.buf[:n]); del self.cdc.buf[:n]
                self.captures.setdefault(i, bytearray()).extend(chunk)
                self.host_bytes += chunk
        self.host_last_read = t

    # -- radio-side aircraft hooks
    def on_tx(self, kind, fw):
        ac = self.aircraft
        if self.now < ac.powered_from:
            return
        if kind == "A0":
            ac.a0_heard += 1
            if ac.a0_heard >= ac.ack_after_a0:
                self.radio.deliver(ac.reply_offset_vis, 0)   # empty ACK
        elif kind == "A1":
            if fw.cfg[3] and fw.a1_index >= ac.confirm_from_a1:
                self.radio.deliver(ac.reply_offset_vis + 40, 6)
        elif kind == "CTRL":
            if fw.bind_done and ac.reply_prob >= 1.0 and ac.bound_identity in (None, fw.identity):
                self.radio.deliver(ac.reply_offset_vis, 1)

    def update_cost(self):
        c = self.costs
        if c.update_all_max > c.update_all:
            return self.rng.uniform(c.update_all, c.update_all_max)
        return c.update_all

    # -- main loop (Multiprotocol.ino 749-826)
    def run(self, until_us, end_bind_at=None, rebind_at=None):
        fw = self.fw
        fw.init()
        deadline = self.now
        while self.now < until_us:
            if rebind_at is not None and self.now >= rebind_at:
                # EdgeTX bind (or RX number re-selection) re-runs protocol init: F35_init.
                fw.bind_in_progress = rebind_at_bind = True
                fw.init(); rebind_at = None
            if end_bind_at is not None and self.now >= end_bind_at:
                fw.end_bind(); end_bind_at = None
            start = max(self.now, deadline)
            self.lateness.append(start - deadline)
            self.now = start
            self.advance_host(self.now)
            st = fw.state
            n_ops = len(self.radio.ops)
            delay = fw.callback()
            spi = len(self.radio.ops) - n_ops
            cost = self.costs.send if st in ("ACQUIRE_SEND_A0", "CONFIRM_A1", "FLIGHT_SEND") else (
                self.costs.listen if "LISTEN" in st else self.costs.poll + spi)
            self.now += cost
            deadline += delay
            calls = 0
            diff = deadline - self.now
            if diff < 0:
                continue  # Short CB: callback runs at once, late
            while self.now < deadline:
                if diff > 900:
                    self.now += self.update_cost()
                    for _ in range(2):
                        d = deadline - self.now
                        if d < 0 or d <= 1500:
                            break
                        self.advance_host(self.now)
                        kind = self.logger.service(self.serial_ok(), self.cdc)
                        c = {"format+copy": self.costs.fmt + self.costs.copy, "copy": self.costs.copy,
                             "idle": self.costs.idle_service, "discard": self.costs.idle_service,
                             "format_overflow": self.costs.fmt}[kind]
                        self.max_service_cost = max(self.max_service_cost, c)
                        self.now += c
                        calls += 1
                        if self.now > deadline:
                            self.service_overruns.append(self.now - deadline)
                    diff = deadline - self.now
                else:
                    self.now = deadline
            if self.track_calls and st == "FLIGHT_LISTEN":
                self.service_calls_per_gap.append(calls)
        self.advance_host(self.now)
        return self


# ---------------------------------------------------------------- host classification exactly as launcher.capture()
def classify(sim_or_bytes, rx_number=None, log_option=0, variant="configurable", chunk=256):
    data = bytes(sim_or_bytes.host_bytes) if isinstance(sim_or_bytes, Sim) else bytes(sim_or_bytes)
    progress = diagnostic.Progress(variant, rx_number=rx_number, log_option=log_option)
    pending = bytearray()
    for i in range(0, len(data), chunk):
        pending.extend(data[i:i + chunk])
        while b"\n" in pending:
            line, _, rest = pending.partition(b"\n")
            pending = bytearray(rest)
            progress.feed(bytes(line) + b"\n")
    meta = progress.summary()
    if pending:
        meta["trailing_fragment_bytes"] = len(pending)
        meta["integrity"] = "partial"
        meta["stage"] = "USB error or trailing fragment: capture is partial."
    return progress, meta
