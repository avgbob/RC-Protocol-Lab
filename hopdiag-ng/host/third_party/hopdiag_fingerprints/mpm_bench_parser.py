"""Parser and session-deduplicator for CC2652P mpm_bench_capture raw RF sniffer logs.

Handles cumulative logs that may contain multiple concatenated sessions, repeated commands,
backward monotonic timestamp resets, and operator markers (M <label>) where controls return
to neutral between active commanded holds.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

_HEADER_RE = re.compile(r"^\S+\s+\d+\s+#\s*session start:\s*mpm_bench_capture\b|^#\s*mpm_bench_capture\b")
_LINE_RE = re.compile(r"^(\S+)\s+(\d+)\s+([<>M!#])\s*(.*)$")
_RAW_RE = re.compile(r"^@raw\s+(\d+)\s+(\d+)\s+([0-9a-fA-F]+)\s+rssi=(-?\d+)")
_BURST_RE = re.compile(r"^@burst\b")
_RSSI_RE = re.compile(r"^@rssi\b")


@dataclass(frozen=True)
class RawPacket:
    """Single parsed @raw packet line with active sniffer state."""

    line_no: int
    session_id: int
    mono_ns: int
    seq: int
    channel_field: int
    hex_data: str
    rssi_dbm: int
    channel: Optional[int]
    sync_cmd: Optional[str]
    bitrate_cmd: Optional[str]
    marker_label: Optional[str]


@dataclass
class SessionSummary:
    """Summary of one logical capture session inside a cumulative log."""

    session_id: int
    start_line: int
    end_line: int
    start_mono_ns: Optional[int] = None
    end_mono_ns: Optional[int] = None
    raw_count: int = 0
    burst_count: int = 0
    rssi_count: int = 0
    command_count: int = 0
    marker_count: int = 0
    fingerprint_sha_prefix: str = ""
    is_duplicate_of: Optional[int] = None


@dataclass
class ParsedBenchLog:
    """Deduplicated representation of an mpm_bench_capture log."""

    total_lines: int
    sessions: List[SessionSummary] = field(default_factory=list)
    unique_session_ids: List[int] = field(default_factory=list)
    duplicate_session_ids: List[int] = field(default_factory=list)
    backward_timestamp_jumps: int = 0
    raw_packets: List[RawPacket] = field(default_factory=list)
    markers: List[Tuple[int, int, int, str]] = field(default_factory=list)
    commands: List[Tuple[int, int, int, str]] = field(default_factory=list)


def parse_mpm_bench_log(lines: List[str], *, deduplicate_sessions: bool = True) -> ParsedBenchLog:
    """Parse mpm_bench_capture log lines, detecting and optionally excluding duplicated sessions."""
    result = ParsedBenchLog(total_lines=len(lines))
    sessions: List[SessionSummary] = []
    cur_sess: Optional[SessionSummary] = None
    last_mono_ns: Optional[int] = None

    cur_ch: Optional[int] = None
    cur_sync: Optional[str] = None
    cur_rate: Optional[str] = None
    cur_marker: Optional[str] = None

    raw_by_session: Dict[int, List[RawPacket]] = {}
    markers_by_session: Dict[int, List[Tuple[int, int, int, str]]] = {}
    cmds_by_session: Dict[int, List[Tuple[int, int, int, str]]] = {}
    sig_tokens: Dict[int, List[str]] = {}

    def start_new_session(line_no: int) -> SessionSummary:
        nonlocal cur_ch, cur_sync, cur_rate, cur_marker
        sid = len(sessions)
        s = SessionSummary(session_id=sid, start_line=line_no, end_line=line_no)
        sessions.append(s)
        raw_by_session[sid] = []
        markers_by_session[sid] = []
        cmds_by_session[sid] = []
        sig_tokens[sid] = []
        cur_ch = None
        cur_sync = None
        cur_rate = None
        cur_marker = None
        return s

    for line_no, raw_line in enumerate(lines, 1):
        line = raw_line.strip()
        if not line:
            continue
        if _HEADER_RE.match(line):
            cur_sess = start_new_session(line_no)
            last_mono_ns = None
            continue

        m = _LINE_RE.match(line)
        if not m:
            if cur_sess is not None:
                cur_sess.end_line = line_no
            continue

        _, mono_s, kind, body = m.groups()
        mono_ns = int(mono_s)

        if cur_sess is None:
            cur_sess = start_new_session(line_no)

        if last_mono_ns is not None and mono_ns < last_mono_ns:
            result.backward_timestamp_jumps += 1
            cur_sess = start_new_session(line_no)
        last_mono_ns = mono_ns

        if cur_sess.start_mono_ns is None:
            cur_sess.start_mono_ns = mono_ns
        cur_sess.end_mono_ns = mono_ns
        cur_sess.end_line = line_no
        sid = cur_sess.session_id

        if kind == ">":
            cur_sess.command_count += 1
            cmd = body.strip()
            cmds_by_session[sid].append((line_no, sid, mono_ns, cmd))
            if len(sig_tokens[sid]) < 40:
                sig_tokens[sid].append(f">{cmd}")
            if cmd.startswith("ch "):
                try:
                    cur_ch = int(cmd.split()[1])
                except (ValueError, IndexError):
                    pass
            elif cmd.startswith("sync "):
                cur_sync = cmd[5:].strip()
            elif cmd.startswith("preset ") or cmd.startswith("rate ") or cmd.startswith("bitrate "):
                cur_rate = cmd.split(None, 1)[1].strip()
        elif kind == "M":
            cur_sess.marker_count += 1
            cur_marker = body.strip()
            markers_by_session[sid].append((line_no, sid, mono_ns, cur_marker))
            if len(sig_tokens[sid]) < 40:
                sig_tokens[sid].append(f"M:{cur_marker}")
        elif kind == "<":
            rm = _RAW_RE.match(body)
            if rm:
                cur_sess.raw_count += 1
                pkt = RawPacket(
                    line_no=line_no,
                    session_id=sid,
                    mono_ns=mono_ns,
                    seq=int(rm.group(1)),
                    channel_field=int(rm.group(2)),
                    hex_data=rm.group(3).upper(),
                    rssi_dbm=int(rm.group(4)),
                    channel=cur_ch,
                    sync_cmd=cur_sync,
                    bitrate_cmd=cur_rate,
                    marker_label=cur_marker,
                )
                raw_by_session[sid].append(pkt)
                if len(sig_tokens[sid]) < 40:
                    sig_tokens[sid].append(f"R:{pkt.mono_ns}:{pkt.hex_data[:16]}")
            elif _BURST_RE.match(body):
                cur_sess.burst_count += 1
            elif _RSSI_RE.match(body):
                cur_sess.rssi_count += 1

    seen_sigs: Dict[str, int] = {}
    for s in sessions:
        sig = f"{s.start_mono_ns}:{s.end_mono_ns}:{s.raw_count}:{'|'.join(sig_tokens[s.session_id])}"
        s.fingerprint_sha_prefix = sig[:64]
        if deduplicate_sessions and sig in seen_sigs:
            s.is_duplicate_of = seen_sigs[sig]
            result.duplicate_session_ids.append(s.session_id)
        else:
            seen_sigs[sig] = s.session_id
            result.unique_session_ids.append(s.session_id)
            result.raw_packets.extend(raw_by_session[s.session_id])
            result.markers.extend(markers_by_session[s.session_id])
            result.commands.extend(cmds_by_session[s.session_id])

    result.sessions = sessions
    return result
