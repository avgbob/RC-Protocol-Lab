"""Deterministic static extractor for DIY-Multiprotocol-TX-Module protocol fingerprints.

Parses Multi_Protos.ino, Multiprotocol.h, and every protocol *_nrf24l01.ino, *_cc2500.ino,
*_a7105.ino, *_cyrf6936.ino, *_ccnrf.ino, *_sx1276.ino, and CABELL_nrf224l01.ino file.
Every extracted feature carries epistemic status and exact {commit, file, line, function} provenance.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .schema import (
    CONFIRMED_CONSTANT,
    DATABASE_SCHEMA_VERSION,
    IMPLEMENTATION_ASSUMPTION,
    RUNTIME_GENERATED,
    UNKNOWN,
    FeatureField,
    Provenance,
)

RF_SWITCH_TO_CHIPSET = {
    "SW_NRF": "NRF24L01",
    "SW_CC2500": "CC2500",
    "SW_A7105": "A7105",
    "SW_CYRF": "CYRF6936",
    "SW_SX1276": "SX1276",
    "0": "NONE_UTILITY",
}

CC2500_FXOSC_HZ = 26_000_000.0


def _git_head_sha(upstream_dir: Path) -> str:
    try:
        out = subprocess.check_output(
            ["git", "-C", str(upstream_dir), "rev-parse", "HEAD"],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        if len(out) == 40:
            return out
    except Exception:
        pass
    return "UNKNOWN_COMMIT"


def _strip_comments_preserve_lines(src: str) -> str:
    """Replace C/C++ comments with spaces while preserving line numbers."""
    out: List[str] = []
    i = 0
    n = len(src)
    in_str = False
    str_ch = ""
    while i < n:
        ch = src[i]
        nxt = src[i + 1] if i + 1 < n else ""
        if in_str:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(src[i + 1])
                i += 2
                continue
            if ch == str_ch:
                in_str = False
            i += 1
            continue
        if ch in ('"', "'"):
            in_str = True
            str_ch = ch
            out.append(ch)
            i += 1
            continue
        if ch == "/" and nxt == "/":
            while i < n and src[i] != "\n":
                out.append(" ")
                i += 1
            continue
        if ch == "/" and nxt == "*":
            out.append("  ")
            i += 2
            while i < n:
                if src[i] == "*" and i + 1 < n and src[i + 1] == "/":
                    out.append("  ")
                    i += 2
                    break
                out.append("\n" if src[i] == "\n" else " ")
                i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _index_functions(lines: List[str]) -> List[Tuple[int, int, str]]:
    """Return list of (start_line_1based, end_line_1based, func_name) for C/C++ functions."""
    func_re = re.compile(
        r"^\s*(?:static\s+)?(?:inline\s+)?(?:const\s+)?(?:unsigned\s+)?"
        r"(?:void|bool|uint8_t|uint16_t|uint32_t|int8_t|int16_t|int32_t|int|char|enum\s+\w+)\s+"
        r"(?:__attribute__\s*\(\([^)]*\)\)\s*)?(\w+)\s*\([^;]*\)\s*(?:\{)?\s*$"
    )
    spans: List[Tuple[int, int, str]] = []
    depth = 0
    cur_name: Optional[str] = None
    cur_start = 1
    pending_name: Optional[str] = None
    pending_start = 1
    for idx, raw in enumerate(lines, 1):
        if depth == 0:
            m = func_re.match(raw)
            if m and m.group(1) not in ("if", "for", "while", "switch", "else"):
                if "{" in raw:
                    cur_name = m.group(1)
                    cur_start = idx
                else:
                    pending_name = m.group(1)
                    pending_start = idx
            elif pending_name and "{" in raw:
                cur_name = pending_name
                cur_start = pending_start
                pending_name = None
            elif pending_name and ";" in raw:
                pending_name = None
        opens = raw.count("{")
        closes = raw.count("}")
        depth += opens - closes
        if depth < 0:
            depth = 0
        if cur_name and depth == 0 and closes > 0:
            spans.append((cur_start, idx, cur_name))
            cur_name = None
    return spans


def _func_at(spans: List[Tuple[int, int, str]], line: int) -> str:
    for s, e, name in spans:
        if s <= line <= e:
            return name
    return "<file-scope>"


def _eval_int_expr(expr: str, macros: Dict[str, int]) -> Optional[int]:
    """Safely evaluate simple integer C macro expressions."""
    expr = expr.strip()
    if not expr:
        return None
    # Strip U/L/UL suffixes on numeric literals
    expr = re.sub(r"\b(0[xX][0-9a-fA-F]+|\d+)[uUlL]+\b", r"\1", expr)
    # Substitute known macros iteratively
    for _ in range(4):
        changed = False
        for k, v in macros.items():
            if k in expr:
                new_expr = re.sub(rf"\b{re.escape(k)}\b", str(v), expr)
                if new_expr != expr:
                    expr = new_expr
                    changed = True
        if not changed:
            break
    if not re.fullmatch(r"[0-9a-fA-FxX\s\+\-\*\/\(\)\<\>\&\|\^\~]+", expr):
        return None
    try:
        val = eval(expr.replace("/", "//"), {"__builtins__": {}}, {})
        if isinstance(val, int):
            return val
    except Exception:
        return None
    return None


def _parse_int_macros_and_enums(clean_src: str) -> Dict[str, int]:
    macros: Dict[str, int] = {}
    for m in re.finditer(r"^\s*#define\s+([A-Za-z_]\w*)\s+([^\n]+)$", clean_src, re.M):
        name, val_s = m.group(1), m.group(2).strip()
        if "(" in name:
            continue
        val = _eval_int_expr(val_s, macros)
        if val is not None:
            macros[name] = val
    for em in re.finditer(r"\benum\b[^{]*\{([^}]*)\}", clean_src, re.S):
        cur = 0
        for item in em.group(1).split(","):
            item = item.strip()
            if not item:
                continue
            if "=" in item:
                k, v = item.split("=", 1)
                k = k.strip()
                ev = _eval_int_expr(v.strip(), macros)
                if ev is not None:
                    cur = ev
                    macros[k] = cur
                    cur += 1
            else:
                if re.fullmatch(r"[A-Za-z_]\w*", item):
                    macros[item] = cur
                    cur += 1
    return macros


def _parse_c_byte_array(body: str, macros: Dict[str, int]) -> List[int]:
    vals: List[int] = []
    for tok in body.split(","):
        tok = tok.strip()
        if not tok:
            continue
        v = _eval_int_expr(tok, macros)
        if v is not None and -128 <= v <= 65535:
            vals.append(v & 0xFF)
    return vals


def _decode_c_string_literal(raw_concat: str) -> bytes:
    """Decode adjacent C string literals like \"\\x05\"\"124\\0 \"\"XBM37\" into raw bytes."""
    parts = re.findall(r'"((?:\\.|[^"\\])*)"', raw_concat)
    joined = "".join(parts)
    out = bytearray()
    i = 0
    n = len(joined)
    while i < n:
        if joined[i] == "\\" and i + 1 < n:
            nxt = joined[i + 1]
            if nxt == "x":
                m = re.match(r"([0-9a-fA-F]{1,2})", joined[i + 2 :])
                if m:
                    out.append(int(m.group(1), 16))
                    i += 2 + len(m.group(1))
                    continue
            elif nxt in "01234567":
                m = re.match(r"([0-7]{1,3})", joined[i + 1 :])
                if m:
                    out.append(int(m.group(1), 8))
                    i += 1 + len(m.group(1))
                    continue
            elif nxt == "n":
                out.append(10)
                i += 2
                continue
            elif nxt == "t":
                out.append(9)
                i += 2
                continue
            else:
                out.append(ord(nxt))
                i += 2
                continue
        out.append(ord(joined[i]))
        i += 1
    return bytes(out)


def _parse_subtype_strings(mp_src: str) -> Dict[str, List[str]]:
    """Parse STR_SUBTYPE_* packed fixed-width strings from Multi_Protos.ino."""
    result: Dict[str, List[str]] = {}
    for m in re.finditer(
        r"const\s+char\s+(STR_SUBTYPE_\w+)\s*\[\s*\]\s*=\s*([^;]+);",
        mp_src,
        re.S,
    ):
        var_name = m.group(1)
        raw = _decode_c_string_literal(m.group(2))
        if not raw:
            result[var_name] = []
            continue
        width = raw[0]
        if width <= 0:
            result[var_name] = []
            continue
        body = raw[1:]
        names: List[str] = []
        for off in range(0, len(body), width):
            chunk = body[off : off + width]
            if not chunk:
                break
            s = chunk.split(b"\x00", 1)[0].decode("latin-1").strip()
            names.append(s)
        result[var_name] = names
    return result


def _parse_proto_strings(mp_src: str) -> Dict[str, str]:
    result: Dict[str, str] = {}
    for m in re.finditer(r'const\s+char\s+(STR_\w+)\s*\[\s*\]\s*=\s*"([^"]*)";', mp_src):
        result[m.group(1)] = m.group(2)
    return result


def _parse_protocol_ids_and_subtype_enums(mh_src: str) -> Tuple[Dict[str, int], Dict[str, Dict[int, str]]]:
    clean = _strip_comments_preserve_lines(mh_src)
    proto_ids: Dict[str, int] = {}
    m_enum = re.search(r"enum\s+Protocols\s*\{([^}]*)\}", clean, re.S)
    if m_enum:
        cur = 0
        for item in m_enum.group(1).split(","):
            item = item.strip()
            if not item:
                continue
            if "=" in item:
                k, v = item.split("=", 1)
                k = k.strip()
                ev = _eval_int_expr(v.strip(), proto_ids)
                if ev is not None:
                    cur = ev
                    proto_ids[k] = cur
                    cur += 1
            elif re.fullmatch(r"[A-Za-z_]\w*", item):
                proto_ids[item] = cur
                cur += 1

    subtype_enums: Dict[str, Dict[int, str]] = {}
    for em in re.finditer(r"enum\s+(\w+)\s*\{([^}]*)\}", clean, re.S):
        ename = em.group(1)
        if ename == "Protocols":
            continue
        cur = 0
        mapping: Dict[int, str] = {}
        local_macros: Dict[str, int] = {}
        for item in em.group(2).split(","):
            item = item.strip()
            if not item:
                continue
            if "=" in item:
                k, v = item.split("=", 1)
                k = k.strip()
                ev = _eval_int_expr(v.strip(), local_macros)
                if ev is not None:
                    cur = ev
                    local_macros[k] = cur
                    mapping[cur] = k
                    cur += 1
            elif re.fullmatch(r"[A-Za-z_]\w*", item):
                local_macros[item] = cur
                mapping[cur] = item
                cur += 1
        if mapping:
            subtype_enums[ename] = mapping
    return proto_ids, subtype_enums


def _map_guard_to_file(up_dir: Path) -> Dict[str, str]:
    """Map #if defined(FOO_INO) guards to actual .ino filenames in Multiprotocol/."""
    guard_map: Dict[str, str] = {}
    for p in sorted(up_dir.glob("*.ino")):
        txt = p.read_text(errors="replace")
        for m in re.finditer(r"^\s*#\s*if(?:def\s+|\s+defined\s*\(\s*)([A-Z0-9_]+_INO)\b", txt, re.M):
            guard = m.group(1)
            # Only map when the file itself is guarded near the top (first 40 lines)
            line_no = txt[: m.start()].count("\n") + 1
            if line_no <= 40:
                guard_map[guard] = p.name
    return guard_map


def _parse_multi_protos_table(
    mp_src: str, up_dir: Path
) -> List[Dict[str, Any]]:
    """Parse every entry in multi_protocols[] from Multi_Protos.ino."""
    proto_strings = _parse_proto_strings(mp_src)
    subtype_strings = _parse_subtype_strings(mp_src)
    guard_to_file = _map_guard_to_file(up_dir)

    lines = mp_src.splitlines()
    entries: List[Dict[str, Any]] = []
    current_guard: Optional[str] = None
    in_table = False

    row_re = re.compile(
        r"\{\s*(PROTO_\w+)\s*,\s*(STR_\w+)\s*,\s*(STR_SUBTYPE_\w+|NO_SUBTYPE)\s*,\s*"
        r"(\d+)\s*,\s*(\w+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\w+)\s*,\s*(\w+)\s*,\s*(\w+)\s*\}"
    )

    for idx, line in enumerate(lines, 1):
        if "multi_protocols[]" in line:
            in_table = True
            continue
        if not in_table:
            continue
        if line.strip().startswith("//"):
            continue
        gm = re.search(r"#\s*if\s+defined\s*\(\s*([A-Z0-9_]+_INO)\s*\)", line)
        if gm:
            current_guard = gm.group(1)
            continue
        if re.match(r"^\s*#\s*endif\b", line):
            current_guard = None
            continue
        rm = row_re.search(line)
        if rm:
            proto_macro = rm.group(1)
            str_macro = rm.group(2)
            sub_macro = rm.group(3)
            nbr_sub = int(rm.group(4))
            opt_type = rm.group(5)
            failsafe = bool(int(rm.group(6)))
            ch_map = bool(int(rm.group(7)))
            rf_switch = rm.group(8)
            init_fn = rm.group(9)
            cb_fn = rm.group(10)

            sub_names = subtype_strings.get(sub_macro, []) if sub_macro != "NO_SUBTYPE" else []
            if nbr_sub > 0 and len(sub_names) < nbr_sub:
                sub_names = sub_names + [f"SUB_{i}" for i in range(len(sub_names), nbr_sub)]
            elif nbr_sub > 0:
                sub_names = sub_names[:nbr_sub]

            ino_file = guard_to_file.get(current_guard or "", "")
            entries.append(
                {
                    "proto_macro": proto_macro,
                    "display_name": proto_strings.get(str_macro, proto_macro.replace("PROTO_", "")),
                    "guard_macro": current_guard or "",
                    "source_file": ino_file,
                    "table_line": idx,
                    "nbr_subtypes": nbr_sub,
                    "subtype_names": sub_names,
                    "option_type": opt_type,
                    "failsafe_supported": failsafe,
                    "channel_map_disable_supported": ch_map,
                    "rf_switch": rf_switch,
                    "init_fn": init_fn,
                    "callback_fn": cb_fn,
                }
            )
    return entries


def _first_match_prov(
    pattern: str,
    src_lines: List[str],
    spans: List[Tuple[int, int, str]],
    commit: str,
    rel_file: str,
    flags: int = 0,
    max_hits: int = 4,
) -> List[Provenance]:
    rx = re.compile(pattern, flags)
    provs: List[Provenance] = []
    for idx, line in enumerate(src_lines, 1):
        if rx.search(line):
            provs.append(
                Provenance(
                    commit=commit,
                    file=rel_file,
                    line=idx,
                    function=_func_at(spans, idx),
                    snippet=line.strip()[:120],
                )
            )
            if len(provs) >= max_hits:
                break
    return provs


def _extract_cc2500_phy(
    clean_src: str, raw_lines: List[str], spans: List[Tuple[int, int, str]], commit: str, rel_file: str, macros: Dict[str, int]
) -> Dict[str, Any]:
    """Decode CC2500 register writes for bitrate, modulation, deviation, and RX bandwidth."""
    regs: Dict[str, int] = {}
    provs: List[Provenance] = []
    # Match CC2500_WriteReg(CC2500_XX_NAME, val) or table pairs {CC2500_XX_NAME, val}
    reg_pat = re.compile(
        r"(?:CC2500_WriteReg\s*\(\s*|\{\s*)(CC2500_[0-9A-F]{2}_[A-Z0-9_]+)\s*,\s*([^,\)\}\n]+)"
    )
    for idx, line in enumerate(raw_lines, 1):
        for m in reg_pat.finditer(line):
            rname = m.group(1)
            val = _eval_int_expr(m.group(2).strip(), macros)
            if val is not None:
                regs[rname] = val & 0xFF
                if any(k in rname for k in ("MDMCFG4", "MDMCFG3", "MDMCFG2", "DEVIATN", "PKTCTRL0")):
                    provs.append(
                        Provenance(commit, rel_file, idx, _func_at(spans, idx), line.strip()[:120])
                    )

    out: Dict[str, Any] = {"provs": provs[:6], "regs": regs}
    if "CC2500_10_MDMCFG4" in regs and "CC2500_11_MDMCFG3" in regs:
        mdm4 = regs["CC2500_10_MDMCFG4"]
        mdm3 = regs["CC2500_11_MDMCFG3"]
        drate_e = mdm4 & 0x0F
        drate_m = mdm3
        bitrate_bps = ((256 + drate_m) * (2**drate_e) / (2**28)) * CC2500_FXOSC_HZ
        out["bitrate_kbps"] = round(bitrate_bps / 1000.0, 2)
        chanbw_e = (mdm4 >> 6) & 0x03
        chanbw_m = (mdm4 >> 4) & 0x03
        bw_hz = CC2500_FXOSC_HZ / (8.0 * (4 + chanbw_m) * (2**chanbw_e))
        out["rx_bandwidth_khz"] = round(bw_hz / 1000.0, 1)
    if "CC2500_15_DEVIATN" in regs:
        dev = regs["CC2500_15_DEVIATN"]
        dev_e = (dev >> 4) & 0x07
        dev_m = dev & 0x07
        dev_hz = (CC2500_FXOSC_HZ / (2**17)) * (8 + dev_m) * (2**dev_e)
        out["deviation_khz"] = round(dev_hz / 1000.0, 2)
    if "CC2500_12_MDMCFG2" in regs:
        mdm2 = regs["CC2500_12_MDMCFG2"]
        mod_fmt = (mdm2 >> 4) & 0x07
        mod_map = {0: "2-FSK", 1: "GFSK", 3: "ASK/OOK", 7: "MSK"}
        out["modulation"] = mod_map.get(mod_fmt, f"CC2500_MOD_{mod_fmt}")
        out["manchester"] = bool((mdm2 >> 3) & 1)
    if "CC2500_08_PKTCTRL0" in regs:
        pkt0 = regs["CC2500_08_PKTCTRL0"]
        out["cc2500_whitening_pn9"] = bool((pkt0 >> 6) & 1)
        out["cc2500_crc_en"] = bool((pkt0 >> 2) & 1)
    return out


def _extract_file_features(
    entry: Dict[str, Any],
    up_dir: Path,
    commit: str,
) -> Dict[str, FeatureField]:
    """Extract all 17 structured feature groups from a protocol's .ino source file."""
    ino_name = entry["source_file"]
    rel_file = f"Multiprotocol/{ino_name}" if ino_name else "Multiprotocol/Multi_Protos.ino"
    table_prov = Provenance(
        commit=commit,
        file="Multiprotocol/Multi_Protos.ino",
        line=entry["table_line"],
        function="multi_protocols[]",
        snippet=f"{entry['proto_macro']} ({entry['display_name']})",
    )

    rf_chipset = RF_SWITCH_TO_CHIPSET.get(entry["rf_switch"], entry["rf_switch"])
    if ino_name.endswith("_ccnrf.ino"):
        rf_chipset = "NRF24L01_OR_CC2500"
    elif ino_name.endswith("_sx1276.ino"):
        rf_chipset = "SX1276"

    if not ino_name or not (up_dir / ino_name).exists():
        unknown = FeatureField(None, UNKNOWN, [table_prov], "Protocol has no dedicated .ino source file.")
        return {
            "rf_chipset": FeatureField(rf_chipset, CONFIRMED_CONSTANT, [table_prov]),
            "emulated_chipset": unknown,
            "modulation_phy": unknown,
            "preamble_sync": unknown,
            "addresses": unknown,
            "identity": unknown,
            "binding": unknown,
            "frequency_hopping": unknown,
            "packet_timing": unknown,
            "burst_dwell": unknown,
            "packet_framing_pid_seq": unknown,
            "bit_ordering_alignment": unknown,
            "whitening_scrambling": unknown,
            "crc_checksum": unknown,
            "error_correction": unknown,
            "control_fields": unknown,
            "telemetry": unknown,
            "receiver_sync_recovery": unknown,
        }

    raw_src = (up_dir / ino_name).read_text(errors="replace")
    clean_src = _strip_comments_preserve_lines(raw_src)
    raw_lines = raw_src.splitlines()
    clean_lines = clean_src.splitlines()
    spans = _index_functions(clean_lines)
    macros = _parse_int_macros_and_enums(clean_src)

    # --- 1. Emulated chipset ---
    emulated: List[str] = []
    emu_provs: List[Provenance] = []
    if re.search(r"\bXN297_(?:Configure|WritePayload|WriteEnhancedPayload|SetTXAddr)\b", clean_src):
        if re.search(r"\bXN297_(?:WriteEnhancedPayload|ReadEnhancedPayload)\b", clean_src):
            emulated.append("XN297L_ENHANCED")
        else:
            emulated.append("XN297")
        emu_provs.extend(_first_match_prov(r"\bXN297_(?:Configure|WritePayload|WriteEnhancedPayload)\b", raw_lines, spans, commit, rel_file))
    if re.search(r"\bssv_pack_dpl\b|\bssv_xor\b", clean_src):
        emulated.append("SSV7241")
        emu_provs.extend(_first_match_prov(r"\bssv_pack_dpl\b|\bssv_xor\b", raw_lines, spans, commit, rel_file))
    if re.search(r"\bBK2425\b|\bBK2423\b|\bBK2421\b", raw_src, re.I):
        emulated.append("BK2425_COMPAT")
        emu_provs.extend(_first_match_prov(r"BK242[135]", raw_lines, spans, commit, rel_file, re.I))
    if re.search(r"\bHS6200_(?:Init|SendPayload|SetTXAddr)\b", clean_src):
        emulated.append("HS6200")
        emu_provs.extend(_first_match_prov(r"\bHS6200_", raw_lines, spans, commit, rel_file))
    if re.search(r"\bLT8900_(?:Config|SetAddress|WritePayload|ReadPayload)\b", clean_src):
        emulated.append("LT8900")
        emu_provs.extend(_first_match_prov(r"\bLT8900_", raw_lines, spans, commit, rel_file))
    if re.search(r"\bRF2500_(?:Init|BuildPayload|SetTXAddr)\b", clean_src):
        emulated.append("RF2500")
        emu_provs.extend(_first_match_prov(r"\bRF2500_", raw_lines, spans, commit, rel_file))
    if re.search(r"\bNRF250K_(?:Init|WritePayload|SetTXAddr)\b", clean_src):
        emulated.append("NRF250K_EMU")
        emu_provs.extend(_first_match_prov(r"\bNRF250K_", raw_lines, spans, commit, rel_file))
    if not emulated:
        if "NRF24L01" in rf_chipset:
            if re.search(r"NRF24L01_01_EN_AA\s*,\s*0x0?[1-9a-fA-F]|NRF24L01_1D_FEATURE|NRF24L01_1C_DYNPD", clean_src):
                emulated.append("NRF24_ESB")
            else:
                emulated.append("NRF24_SB")
            emu_provs.extend(_first_match_prov(r"NRF24L01_Initialize|NRF24L01_WritePayload", raw_lines, spans, commit, rel_file))
        elif rf_chipset == "CC2500":
            emulated.append("CC2500_NATIVE")
            emu_provs.extend(_first_match_prov(r"CC2500_", raw_lines, spans, commit, rel_file))
        elif rf_chipset == "A7105":
            emulated.append("A7105_NATIVE")
            emu_provs.extend(_first_match_prov(r"A7105_", raw_lines, spans, commit, rel_file))
        elif rf_chipset == "CYRF6936":
            emulated.append("CYRF6936_NATIVE")
            emu_provs.extend(_first_match_prov(r"CYRF_", raw_lines, spans, commit, rel_file))
        elif rf_chipset == "SX1276":
            emulated.append("SX1276_LORA")
            emu_provs.extend(_first_match_prov(r"SX1276_", raw_lines, spans, commit, rel_file))

    emulated_field = FeatureField(
        emulated if emulated else ["UNKNOWN"],
        CONFIRMED_CONSTANT if emulated else UNKNOWN,
        emu_provs or [table_prov],
    )

    # --- 2. Modulation, bitrate, deviation, bandwidth ---
    bitrates_kbps: List[float] = []
    phy_provs: List[Provenance] = []
    modulation = "GFSK"
    deviation_khz: Optional[float] = None
    rx_bandwidth_khz: Optional[float] = None

    if re.search(r"NRF24L01_BR_250K|XN297_250K|NRF250K_", clean_src):
        bitrates_kbps.append(250.0)
        phy_provs.extend(_first_match_prov(r"NRF24L01_BR_250K|XN297_250K|NRF250K_", raw_lines, spans, commit, rel_file))
    if re.search(r"NRF24L01_BR_1M|XN297_1M|CYRF_GFSK1M_Init", clean_src):
        bitrates_kbps.append(1000.0)
        phy_provs.extend(_first_match_prov(r"NRF24L01_BR_1M|XN297_1M|CYRF_GFSK1M_Init", raw_lines, spans, commit, rel_file))
    if re.search(r"NRF24L01_BR_2M", clean_src):
        bitrates_kbps.append(2000.0)
        phy_provs.extend(_first_match_prov(r"NRF24L01_BR_2M", raw_lines, spans, commit, rel_file))

    cc_phy: Dict[str, Any] = {}
    if rf_chipset == "CC2500" or "CC2500" in clean_src:
        cc_phy = _extract_cc2500_phy(clean_src, raw_lines, spans, commit, rel_file, macros)
        if "bitrate_kbps" in cc_phy and cc_phy["bitrate_kbps"] not in bitrates_kbps:
            bitrates_kbps.append(cc_phy["bitrate_kbps"])
        if "modulation" in cc_phy:
            modulation = cc_phy["modulation"]
        deviation_khz = cc_phy.get("deviation_khz")
        rx_bandwidth_khz = cc_phy.get("rx_bandwidth_khz")
        phy_provs.extend(cc_phy.get("provs", []))

    if rf_chipset == "A7105":
        modulation = "GFSK"
        if not bitrates_kbps:
            # A7105 default in MultiProtocol is 500 kbps (DATARATE=0x00 -> 500 kbps)
            bitrates_kbps.append(500.0)
            phy_provs.extend(_first_match_prov(r"A7105_Init|A7105_0E_DATA_RATE", raw_lines, spans, commit, rel_file))
    elif rf_chipset == "CYRF6936":
        if re.search(r"CYRF_GFSK1M_Init", clean_src):
            modulation = "GFSK"
            if 1000.0 not in bitrates_kbps:
                bitrates_kbps.append(1000.0)
        else:
            modulation = "DSSS_GFSK"
            if not bitrates_kbps:
                bitrates_kbps.append(1000.0)
            phy_provs.extend(_first_match_prov(r"CYRF_Config|CYRF_SetTxRxMode|CYRF_ConfigSOPCode", raw_lines, spans, commit, rel_file))
    elif rf_chipset == "SX1276":
        modulation = "LORA_FSK"
        phy_provs.extend(_first_match_prov(r"SX1276_", raw_lines, spans, commit, rel_file))
    elif "NRF24L01" in rf_chipset and not bitrates_kbps:
        # NRF24L01_Initialize() defaults RF_SETUP to 1 Mbps
        bitrates_kbps.append(1000.0)
        phy_provs.extend(_first_match_prov(r"NRF24L01_Initialize", raw_lines, spans, commit, rel_file))

    phy_status = CONFIRMED_CONSTANT if phy_provs else IMPLEMENTATION_ASSUMPTION
    modulation_phy_field = FeatureField(
        {
            "modulation": modulation,
            "bitrates_kbps": sorted(set(bitrates_kbps)),
            "deviation_khz": deviation_khz,
            "rx_bandwidth_khz": rx_bandwidth_khz,
        },
        phy_status,
        phy_provs[:6] or [table_prov],
    )

    # --- 3. Preamble & sync patterns ---
    preamble_info: Dict[str, Any] = {}
    pre_provs: List[Provenance] = []
    if "XN297" in emulated or "XN297L_ENHANCED" in emulated:
        preamble_info = {"preamble_hex": "710F55", "preamble_bytes": 3, "type": "XN297_PREAMBLE"}
        pre_provs.extend(emu_provs[:2])
    elif "LT8900" in emulated:
        m_lt = re.search(r"LT8900_Config\s*\(\s*([^,]+)\s*,\s*([^,]+)\s*,", clean_src)
        preamble_info = {
            "type": "LT8900_PREAMBLE_AND_TRAILER",
            "preamble_bytes": _eval_int_expr(m_lt.group(1), macros) if m_lt else None,
            "trailer_bits": _eval_int_expr(m_lt.group(2), macros) if m_lt else None,
        }
        pre_provs.extend(_first_match_prov(r"LT8900_Config", raw_lines, spans, commit, rel_file))
    elif "NRF24L01" in rf_chipset or "NRF250K_EMU" in emulated:
        aw_m = re.search(r"NRF24L01_03_SETUP_AW\s*,\s*([^)\n]+)", clean_src)
        aw_val = _eval_int_expr(aw_m.group(1), macros) if aw_m else None
        addr_bytes = (aw_val + 2) if aw_val in (1, 2, 3) else 5
        preamble_info = {
            "preamble_hex": "AA_OR_55",
            "preamble_bytes": 1,
            "address_width_bytes": addr_bytes,
            "type": "NRF24_HARDWARE_PREAMBLE",
        }
        pre_provs.extend(_first_match_prov(r"NRF24L01_03_SETUP_AW|NRF24L01_10_TX_ADDR|NRF24L01_Initialize", raw_lines, spans, commit, rel_file))
    elif rf_chipset == "CC2500":
        sync1 = cc_phy.get("regs", {}).get("CC2500_04_SYNC1")
        sync0 = cc_phy.get("regs", {}).get("CC2500_05_SYNC0")
        preamble_info = {
            "type": "CC2500_SYNC_WORD",
            "sync_word_hex": f"{sync1:02X}{sync0:02X}" if (sync1 is not None and sync0 is not None) else None,
        }
        pre_provs.extend(_first_match_prov(r"CC2500_04_SYNC1|CC2500_05_SYNC0|CC2500_12_MDMCFG2", raw_lines, spans, commit, rel_file))
    elif rf_chipset == "A7105":
        id_m = re.search(r"A7105_WriteID\s*\(\s*([^)\n]+)\)", clean_src)
        id_val = _eval_int_expr(id_m.group(1), macros) if id_m else None
        preamble_info = {
            "type": "A7105_4BYTE_ID_CODE",
            "id_code_hex": f"{id_val:08X}" if id_val is not None else None,
        }
        pre_provs.extend(_first_match_prov(r"A7105_WriteID", raw_lines, spans, commit, rel_file))
    elif rf_chipset == "CYRF6936":
        preamble_info = {"type": "CYRF6936_SOP_PN_CODE"}
        pre_provs.extend(_first_match_prov(r"CYRF_ConfigSOPCode|CYRF_ConfigDataCode", raw_lines, spans, commit, rel_file))
    else:
        preamble_info = {"type": "UNKNOWN"}

    preamble_field = FeatureField(
        preamble_info,
        CONFIRMED_CONSTANT if pre_provs else UNKNOWN,
        pre_provs[:4] or [table_prov],
    )

    # --- 4. Bind addresses & flight-address construction ---
    static_addrs: List[Dict[str, Any]] = []
    addr_provs: List[Provenance] = []
    arr_re = re.compile(
        r"(?:static\s+)?(?:const\s+)?uint8_t\s+(?:PROGMEM\s+)?(\w*(?:addr|ADDR|bind|BIND|id|ID|sync|SYNC)\w*)\s*"
        r"\[\s*\d*\s*\]\s*=\s*\{([^}]+)\}",
        re.S,
    )
    for m in arr_re.finditer(clean_src):
        vname = m.group(1)
        if any(skip in vname.lower() for skip in ("freq", "chan", "hop", "table", "xor", "scramble")):
            continue
        arr = _parse_c_byte_array(m.group(2), macros)
        if 2 <= len(arr) <= 8:
            ln = clean_src[: m.start()].count("\n") + 1
            hex_s = "".join(f"{b:02X}" for b in arr)
            static_addrs.append({"name": vname, "hex": hex_s, "bytes": arr, "length": len(arr)})
            addr_provs.append(Provenance(commit, rel_file, ln, _func_at(spans, ln), raw_lines[ln - 1].strip()[:120]))

    # Also catch string literal addresses like XN297_SetTXAddr((uint8_t *)"\xcc\xcc\xcc\xcc\xcc", 5)
    for m in re.finditer(r'(?:SetTXAddr|WriteRegisterMulti\s*\([^,]+,)\s*(?:\([^)]*\))?\s*("[^"]+")', raw_src):
        raw_b = _decode_c_string_literal(m.group(1))
        if 3 <= len(raw_b) <= 8:
            ln = raw_src[: m.start()].count("\n") + 1
            hex_s = raw_b.hex().upper()
            static_addrs.append({"name": "<inline_literal>", "hex": hex_s, "bytes": list(raw_b), "length": len(raw_b)})
            addr_provs.append(Provenance(commit, rel_file, ln, _func_at(spans, ln), raw_lines[ln - 1].strip()[:120]))

    uses_rx_tx_addr = bool(re.search(r"\brx_tx_addr\b", clean_src))
    flight_addr_mode = "RUNTIME_RX_TX_ADDR" if uses_rx_tx_addr else ("STATIC_ADDRESS" if static_addrs else "UNKNOWN")
    if uses_rx_tx_addr and not addr_provs:
        addr_provs.extend(_first_match_prov(r"\brx_tx_addr\b", raw_lines, spans, commit, rel_file))
    addr_status = (
        CONFIRMED_CONSTANT
        if (static_addrs and not uses_rx_tx_addr)
        else (RUNTIME_GENERATED if uses_rx_tx_addr else UNKNOWN)
    )
    addresses_field = FeatureField(
        {
            "static_addresses": static_addrs[:12],
            "flight_address_mode": flight_addr_mode,
            "uses_rx_tx_addr": uses_rx_tx_addr,
        },
        addr_status,
        addr_provs[:6] or [table_prov],
    )

    # --- 5. Identity length, derivation, and checksum ---
    id_indices = [int(x) for x in re.findall(r"\brx_tx_addr\s*\[\s*(\d+)\s*\]", clean_src)]
    id_len = (max(id_indices) + 1) if id_indices else None
    id_sources: List[str] = []
    id_provs: List[Provenance] = []
    if re.search(r"\bMProtocol_id\b|\brx_tx_addr\b", clean_src):
        id_sources.append("MProtocol_id/rx_tx_addr")
        id_provs.extend(_first_match_prov(r"\bMProtocol_id\b|\brx_tx_addr\b", raw_lines, spans, commit, rel_file))
    if re.search(r"\bRX_num\b", clean_src):
        id_sources.append("RX_num")
        id_provs.extend(_first_match_prov(r"\bRX_num\b", raw_lines, spans, commit, rel_file))
    has_id_checksum = bool(
        re.search(r"(?:rx_tx_addr\[\d+\]\s*[\+\^]\s*rx_tx_addr\[\d+\])|crc8.*rx_tx_addr", clean_src)
    )
    identity_field = FeatureField(
        {
            "identity_length_bytes": id_len,
            "derivation_sources": id_sources,
            "has_id_checksum_or_crc": has_id_checksum,
        },
        RUNTIME_GENERATED if id_sources else UNKNOWN,
        id_provs[:4] or [table_prov],
    )

    # --- 6. Binding frequencies & procedures ---
    autobind = bool(re.search(r"\bBIND_IN_PROGRESS\b", clean_src))
    bind_provs = _first_match_prov(r"IS_BIND_IN_PROGRESS|BIND_IN_PROGRESS|BIND_CH|bind_counter", raw_lines, spans, commit, rel_file)
    bind_channels: List[int] = []
    for k, v in macros.items():
        if re.search(r"BIND.*(?:CH|FREQ|RF)", k, re.I) and 0 <= v <= 125:
            bind_channels.append(v)
    bind_count_vals = [
        v for k, v in macros.items() if re.search(r"BIND_COUNT", k, re.I) and v > 0
    ]
    binding_field = FeatureField(
        {
            "procedure": "AUTOBIND_ON_INIT" if autobind else ("MANUAL_BIND_FLAG" if bind_provs else "NONE_OR_UNKNOWN"),
            "bind_channels": sorted(set(bind_channels)),
            "bind_freqs_mhz": [2400 + c for c in sorted(set(bind_channels))],
            "bind_count": bind_count_vals[0] if bind_count_vals else None,
        },
        CONFIRMED_CONSTANT if (bind_channels or bind_count_vals or autobind) else (IMPLEMENTATION_ASSUMPTION if bind_provs else UNKNOWN),
        bind_provs[:4] or [table_prov],
    )

    # --- 7. Frequency sets & hopping algorithms ---
    freq_tables: List[Dict[str, Any]] = []
    freq_provs: List[Provenance] = []
    freq_arr_re = re.compile(
        r"(?:static\s+)?(?:const\s+)?uint8_t\s+(?:PROGMEM\s+)?(\w*(?:freq|FREQ|chan|CHAN|hop|HOP|rf_ch|RF_CH)\w*)\s*"
        r"(?:\[\s*\d*\s*\])+\s*=\s*\{([^;]+?)\}\s*;",
        re.S,
    )
    all_channels: List[int] = []
    for m in freq_arr_re.finditer(clean_src):
        vname = m.group(1)
        body = m.group(2).replace("{", " ").replace("}", " ")
        arr = _parse_c_byte_array(body, macros)
        valid_ch = [c for c in arr if 0 <= c <= 125]
        if valid_ch:
            ln = clean_src[: m.start()].count("\n") + 1
            freq_tables.append({"name": vname, "channels": valid_ch[:64], "count": len(valid_ch)})
            all_channels.extend(valid_ch)
            freq_provs.append(Provenance(commit, rel_file, ln, _func_at(spans, ln), raw_lines[ln - 1].strip()[:120]))

    # Also capture direct hopping_frequency[i] = const;
    for m in re.finditer(r"hopping_frequency\s*\[\s*\d+\s*\]\s*=\s*([^;\n]+);", clean_src):
        val = _eval_int_expr(m.group(1), macros)
        if val is not None and 0 <= val <= 125:
            all_channels.append(val)
            ln = clean_src[: m.start()].count("\n") + 1
            freq_provs.append(Provenance(commit, rel_file, ln, _func_at(spans, ln), raw_lines[ln - 1].strip()[:120]))

    # Also capture direct RF_CH constant writes (e.g. NRF24L01_05_RF_CH, 0x32)
    for m in re.finditer(r"(?:NRF24L01_05_RF_CH|XN297_RFChannel|LT8900_SetChannel|A7105_0F_CHANNEL)\s*,\s*([^)\n]+)\)", clean_src):
        val = _eval_int_expr(m.group(1), macros)
        if val is not None and 0 <= val <= 125:
            all_channels.append(val)

    unique_ch = sorted(set(all_channels))
    hop_alg = "UNKNOWN"
    if re.search(r"hopping_frequency\s*\[\s*hopping_frequency_no", clean_src):
        if re.search(r"rx_tx_addr.*hopping_frequency|hopping_frequency.*rx_tx_addr", clean_src, re.S):
            hop_alg = "PER_ID_DERIVED_TABLE"
        elif freq_tables:
            hop_alg = "STATIC_TABLE_CYCLIC"
        else:
            hop_alg = "COMPUTED_TABLE_CYCLIC"
    elif re.search(r"hopping_frequency_no\s*\+\+|hopping_frequency_no\s*=", clean_src):
        hop_alg = "LINEAR_OR_MODULAR_HOP"
    elif len(unique_ch) == 1:
        hop_alg = "SINGLE_CHANNEL"
    elif freq_tables:
        hop_alg = "STATIC_TABLE"

    if not freq_provs:
        freq_provs.extend(_first_match_prov(r"hopping_frequency|RF_CH|XN297_Hopping|CC2500_0A_CHANNR|A7105_0F_CHANNEL", raw_lines, spans, commit, rel_file))

    freq_field = FeatureField(
        {
            "hopping_algorithm": hop_alg,
            "channel_count_unique": len(unique_ch),
            "channels": unique_ch[:80],
            "freqs_mhz": [2400 + c for c in unique_ch[:80]],
            "tables": freq_tables[:8],
        },
        CONFIRMED_CONSTANT if (unique_ch and hop_alg != "PER_ID_DERIVED_TABLE") else (RUNTIME_GENERATED if hop_alg == "PER_ID_DERIVED_TABLE" else UNKNOWN),
        freq_provs[:6] or [table_prov],
    )

    # --- 8. Packet lengths & transmission intervals ---
    pkt_lens: List[int] = []
    pkt_provs: List[Provenance] = []
    for k, v in macros.items():
        if re.search(r"(?:PACKET|PAYLOAD)_(?:SIZE|LEN|LENGTH)", k, re.I) and 1 <= v <= 128:
            pkt_lens.append(v)
    for m in re.finditer(
        r"(?:WritePayload|WriteEnhancedPayload|SendPayload|WriteData)\s*\([^,]+,\s*([^,\)\n]+)",
        clean_src,
    ):
        v = _eval_int_expr(m.group(1), macros)
        if v is not None and 1 <= v <= 128:
            pkt_lens.append(v)
            ln = clean_src[: m.start()].count("\n") + 1
            pkt_provs.append(Provenance(commit, rel_file, ln, _func_at(spans, ln), raw_lines[ln - 1].strip()[:120]))

    periods_us: List[int] = []
    for k, v in macros.items():
        if re.search(r"(?:PACKET|BIND|TX)_PERIOD", k, re.I) and 100 <= v <= 200000:
            periods_us.append(v)
    # Extract return <expr>; inside callback function
    cb_name = entry["callback_fn"]
    cb_span = next(((s, e) for s, e, nm in spans if nm == cb_name), None)
    if cb_span:
        for ln in range(cb_span[0], cb_span[1] + 1):
            m = re.search(r"\breturn\s+([^;\n]+);", clean_lines[ln - 1])
            if m:
                v = _eval_int_expr(m.group(1), macros)
                if v is not None and 100 <= v <= 200000:
                    periods_us.append(v)
                    pkt_provs.append(Provenance(commit, rel_file, ln, cb_name, raw_lines[ln - 1].strip()[:120]))

    packet_timing_field = FeatureField(
        {
            "packet_lengths_bytes": sorted(set(pkt_lens)),
            "periods_us": sorted(set(periods_us)),
            "primary_period_us": min(periods_us) if periods_us else None,
        },
        CONFIRMED_CONSTANT if (pkt_lens or periods_us) else UNKNOWN,
        pkt_provs[:6] or [table_prov],
    )

    # --- 9. Burst repetitions & dwell periods ---
    consec_writes = 0
    max_consec = 0
    burst_provs: List[Provenance] = []
    for idx, line in enumerate(clean_lines, 1):
        if re.search(r"(?:WritePayload|ReSendPayload|WriteEnhancedPayload)\s*\(", line):
            consec_writes += 1
            if consec_writes > max_consec:
                max_consec = consec_writes
            if consec_writes >= 2:
                burst_provs.append(Provenance(commit, rel_file, idx, _func_at(spans, idx), raw_lines[idx - 1].strip()[:120]))
        elif line.strip():
            consec_writes = 0
    has_resend_loop = bool(re.search(r"ReSendPayload|packet_count\s*%|repeat", clean_src, re.I))
    burst_field = FeatureField(
        {
            "consecutive_payload_writes": max_consec if max_consec > 0 else 1,
            "has_repeat_or_dwell_logic": has_resend_loop or max_consec >= 2,
        },
        CONFIRMED_CONSTANT if max_consec >= 2 else (IMPLEMENTATION_ASSUMPTION if has_resend_loop else UNKNOWN),
        burst_provs[:4] or [table_prov],
    )

    # --- 10. Packet framing, PID & sequence counters ---
    has_pid = bool(re.search(r"\bpid\b|WriteEnhancedPayload|ssv_pack_dpl|NRF24L01_1D_FEATURE", clean_src, re.I))
    has_seq = bool(re.search(r"\bpacket_count\b|\bseq\b|\bcounter\b", clean_src, re.I))
    frame_provs = _first_match_prov(r"WriteEnhancedPayload|ssv_pack_dpl|packet_count|\bpid\b", raw_lines, spans, commit, rel_file)
    framing_field = FeatureField(
        {
            "framing_family": emulated[0] if emulated else "UNKNOWN",
            "uses_pid": has_pid,
            "uses_sequence_counter": has_seq,
        },
        CONFIRMED_CONSTANT if frame_provs else IMPLEMENTATION_ASSUMPTION,
        frame_provs[:4] or [table_prov],
    )

    # --- 11. Bit ordering & alignment ---
    uses_bit_rev = bool(re.search(r"\bbit_reverse\b", clean_src)) or any(
        e in emulated for e in ("XN297", "XN297L_ENHANCED", "LT8900", "RF2500")
    )
    uses_9bit_pcf = any(e in emulated for e in ("NRF24_ESB", "XN297L_ENHANCED", "SSV7241", "HS6200"))
    bit_provs = _first_match_prov(r"bit_reverse|ssv_pack_dpl|WriteEnhancedPayload|HS6200_SendPayload", raw_lines, spans, commit, rel_file)
    bit_order_field = FeatureField(
        {
            "bit_order": "LSB_FIRST_OR_BIT_REVERSED" if uses_bit_rev else "MSB_FIRST",
            "uses_bit_reverse": uses_bit_rev,
            "has_9bit_pcf_1bit_shift": uses_9bit_pcf,
        },
        CONFIRMED_CONSTANT if (bit_provs or emulated) else UNKNOWN,
        bit_provs[:4] or emu_provs[:2] or [table_prov],
    )

    # --- 12. Whitening, scrambling & XOR tables ---
    scramblers: List[str] = []
    scr_provs: List[Provenance] = []
    if re.search(r"XN297_SCRAMBLED", clean_src):
        scramblers.append("XN297_LFSR_X7_X3_1_SEED_0x71")
        scr_provs.extend(_first_match_prov(r"XN297_SCRAMBLED", raw_lines, spans, commit, rel_file))
    if re.search(r"XN297_UNSCRAMBLED", clean_src):
        scramblers.append("XN297_UNSCRAMBLED")
        scr_provs.extend(_first_match_prov(r"XN297_UNSCRAMBLED", raw_lines, spans, commit, rel_file))
    if "SSV7241" in emulated:
        scramblers.append("SSV7241_XOR_TABLE_30B")
        scr_provs.extend(_first_match_prov(r"ssv_xor", raw_lines, spans, commit, rel_file))
    if "HS6200" in emulated:
        scramblers.append("HS6200_SCRAMBLE_TABLE")
        scr_provs.extend(emu_provs[:2])
    if "RF2500" in emulated:
        scramblers.append("RF2500_SCRAMBLE_TABLE")
        scr_provs.extend(emu_provs[:2])
    if cc_phy.get("cc2500_whitening_pn9"):
        scramblers.append("CC2500_PN9_WHITENING")
        scr_provs.extend(cc_phy.get("provs", [])[:2])
    if re.search(r"A7105_1F_CODE_I.*0x0[1-9a-fA-F]|A7105_20_CODE_II", clean_src):
        scramblers.append("A7105_HARDWARE_WHITENING")
        scr_provs.extend(_first_match_prov(r"A7105_1F_CODE_I|A7105_20_CODE_II", raw_lines, spans, commit, rel_file))
    if rf_chipset == "CYRF6936" and re.search(r"CYRF_ConfigDataCode|pn_codes|pncodes", clean_src, re.I):
        scramblers.append("CYRF6936_DSSS_PN_CODE")
        scr_provs.extend(_first_match_prov(r"CYRF_ConfigDataCode|pncode", raw_lines, spans, commit, rel_file, re.I))
    if re.search(r"\b(?:xor|scramble|whiten)\w*\s*\[", clean_src, re.I) and not scramblers:
        scramblers.append("CUSTOM_XOR_TABLE")
        scr_provs.extend(_first_match_prov(r"(?:xor|scramble|whiten)\w*\s*\[", raw_lines, spans, commit, rel_file, re.I))

    whitening_field = FeatureField(
        {"algorithms": scramblers if scramblers else ["NONE_DETECTED"]},
        CONFIRMED_CONSTANT if scramblers else IMPLEMENTATION_ASSUMPTION,
        scr_provs[:4] or [table_prov],
    )

    # --- 13. CRC algorithms & application-level checksums ---
    crcs: List[str] = []
    crc_provs: List[Provenance] = []
    if re.search(r"XN297_CRCEN", clean_src):
        crcs.append("XN297_CRC16_CCITT_0x1021")
        crc_provs.extend(_first_match_prov(r"XN297_CRCEN", raw_lines, spans, commit, rel_file))
    if "SSV7241" in emulated:
        crcs.append("SSV7241_CRC16_CCITT_INIT_0x3C18")
        crc_provs.extend(_first_match_prov(r"crc\s*=\s*0x3c18", raw_lines, spans, commit, rel_file, re.I))
    if re.search(r"NRF24L01_00_EN_CRC", clean_src):
        if re.search(r"NRF24L01_00_CRCO", clean_src):
            crcs.append("NRF24_HW_CRC16_CCITT")
        else:
            crcs.append("NRF24_HW_CRC8")
        crc_provs.extend(_first_match_prov(r"NRF24L01_00_EN_CRC|NRF24L01_00_CRCO", raw_lines, spans, commit, rel_file))
    if cc_phy.get("cc2500_crc_en"):
        crcs.append("CC2500_HW_CRC16_0x8005")
        crc_provs.extend(cc_phy.get("provs", [])[:2])
    if re.search(r"crc16_update|crc8|CRC8|calc_crc", clean_src):
        crcs.append("SOFTWARE_CRC")
        crc_provs.extend(_first_match_prov(r"crc16_update|crc8|CRC8|calc_crc", raw_lines, spans, commit, rel_file))
    if re.search(r"(?:sum|checksum|chk)\s*\+=", clean_src, re.I):
        crcs.append("APP_SUM8_CHECKSUM")
        crc_provs.extend(_first_match_prov(r"(?:sum|checksum|chk)\s*\+=", raw_lines, spans, commit, rel_file, re.I))
    if re.search(r"(?:sum|checksum|chk)\s*\^=", clean_src, re.I):
        crcs.append("APP_XOR8_CHECKSUM")
        crc_provs.extend(_first_match_prov(r"(?:sum|checksum|chk)\s*\^=", raw_lines, spans, commit, rel_file, re.I))

    crc_field = FeatureField(
        {"mechanisms": sorted(set(crcs)) if crcs else ["NONE_OR_HW_DEFAULT"]},
        CONFIRMED_CONSTANT if crcs else IMPLEMENTATION_ASSUMPTION,
        crc_provs[:6] or [table_prov],
    )

    # --- 14. Error correction & redundant encoding ---
    ecc: List[str] = []
    ecc_provs: List[Provenance] = []
    if cc_phy.get("manchester"):
        ecc.append("MANCHESTER")
    if re.search(r"LT8900_FEC|FEC_EN|fec", clean_src):
        ecc.append("FEC")
        ecc_provs.extend(_first_match_prov(r"LT8900_FEC|FEC_EN|\bfec\b", raw_lines, spans, commit, rel_file))
    if "RF2500" in emulated:
        ecc.append("RF2500_4X_REDUNDANT_FEC")
        ecc_provs.extend(emu_provs[:2])
    if rf_chipset == "CYRF6936" and modulation == "DSSS_GFSK":
        ecc.append("CYRF_DSSS_SPREADING")
    if max_consec >= 2:
        ecc.append(f"PACKET_BURST_REPEAT_{max_consec}X")
    ecc_field = FeatureField(
        {"mechanisms": ecc if ecc else ["NONE"]},
        CONFIRMED_CONSTANT if ecc else IMPLEMENTATION_ASSUMPTION,
        ecc_provs[:4] or [table_prov],
    )

    # --- 15. Control field positions, bit widths & ranges ---
    ctrl_calls: List[Dict[str, Any]] = []
    ctrl_provs: List[Provenance] = []
    ctrl_re = re.compile(
        r"(convert_channel_(?:8b|10b|16b_limit|16b_nolimit|ppm|sbus|frsky)|Channel_data\s*\[\s*\w+\s*\])\s*(?:\(([^)\n]*)\))?"
    )
    for idx, line in enumerate(clean_lines, 1):
        for m in ctrl_re.finditer(line):
            fn = m.group(1)
            args = (m.group(2) or "").strip()
            ctrl_calls.append({"call": fn, "args": args[:60], "line": idx})
            if len(ctrl_provs) < 6:
                ctrl_provs.append(Provenance(commit, rel_file, idx, _func_at(spans, idx), raw_lines[idx - 1].strip()[:120]))
    control_field = FeatureField(
        {
            "channel_mapping_calls_count": len(ctrl_calls),
            "sample_mappings": ctrl_calls[:12],
        },
        CONFIRMED_CONSTANT if ctrl_calls else UNKNOWN,
        ctrl_provs or [table_prov],
    )

    # --- 16. Telemetry framing ---
    has_telem = bool(re.search(r"_TELEMETRY\b|telemetry_link|v_lipo|RX_LQI|RSSI", clean_src))
    telem_provs = _first_match_prov(r"_TELEMETRY\b|telemetry_link|RX_EN", raw_lines, spans, commit, rel_file)
    telemetry_field = FeatureField(
        {
            "supported": has_telem,
            "has_rx_turnaround": bool(re.search(r"SetTxRxMode\s*\(\s*RX_EN\s*\)", clean_src)),
        },
        CONFIRMED_CONSTANT if has_telem else IMPLEMENTATION_ASSUMPTION,
        telem_provs[:4] or [table_prov],
    )

    # --- 17. Receiver synchronization & recovery behavior ---
    rx_recovery_notes: List[str] = []
    if autobind:
        rx_recovery_notes.append("AUTOBIND_ON_POWERUP")
    if entry["failsafe_supported"]:
        rx_recovery_notes.append("FAILSAFE_FRAMES_SUPPORTED")
    if has_telem:
        rx_recovery_notes.append("BIDIRECTIONAL_RX_TURNAROUND")
    if "NRF24_ESB" in emulated or "XN297L_ENHANCED" in emulated:
        rx_recovery_notes.append("ENHANCED_PID_ACK_FRAMING")
    rx_field = FeatureField(
        {
            "observed_tx_side_behaviors": rx_recovery_notes,
            "rx_internal_timeout_recovery": "UNKNOWN_FROM_TX_FIRMWARE_ALONE",
        },
        IMPLEMENTATION_ASSUMPTION if rx_recovery_notes else UNKNOWN,
        [table_prov],
        notes="TX firmware alone does not prove RX internal timeout/recovery without bench RX testing.",
    )

    return {
        "rf_chipset": FeatureField(rf_chipset, CONFIRMED_CONSTANT, [table_prov]),
        "emulated_chipset": emulated_field,
        "modulation_phy": modulation_phy_field,
        "preamble_sync": preamble_field,
        "addresses": addresses_field,
        "identity": identity_field,
        "binding": binding_field,
        "frequency_hopping": freq_field,
        "packet_timing": packet_timing_field,
        "burst_dwell": burst_field,
        "packet_framing_pid_seq": framing_field,
        "bit_ordering_alignment": bit_order_field,
        "whitening_scrambling": whitening_field,
        "crc_checksum": crc_field,
        "error_correction": ecc_field,
        "control_fields": control_field,
        "telemetry": telemetry_field,
        "receiver_sync_recovery": rx_field,
    }


def extract_database(upstream_dir: Path, commit_override: Optional[str] = None) -> Dict[str, Any]:
    """Deterministically extract the complete MultiProtocol fingerprint database."""
    up_dir = Path(upstream_dir)
    mp_dir = up_dir / "Multiprotocol"
    if not mp_dir.is_dir():
        raise FileNotFoundError(f"Multiprotocol directory not found under {up_dir}")

    commit = commit_override or _git_head_sha(up_dir)
    mp_src = (mp_dir / "Multi_Protos.ino").read_text(errors="replace")
    mh_src = (mp_dir / "Multiprotocol.h").read_text(errors="replace")

    proto_ids, _subtype_enums = _parse_protocol_ids_and_subtype_enums(mh_src)
    table_entries = _parse_multi_protos_table(mp_src, mp_dir)

    protocols_out: List[Dict[str, Any]] = []
    subtypes_out: List[Dict[str, Any]] = []
    chipset_counts: Dict[str, int] = {}
    emulated_counts: Dict[str, int] = {}

    for entry in table_entries:
        feats = _extract_file_features(entry, mp_dir, commit)
        pid = proto_ids.get(entry["proto_macro"])
        rf_chip = feats["rf_chipset"].value
        chipset_counts[rf_chip] = chipset_counts.get(rf_chip, 0) + 1
        for emu in feats["emulated_chipset"].value or []:
            emulated_counts[emu] = emulated_counts.get(emu, 0) + 1

        proto_record = {
            "protocol_id": pid,
            "protocol_macro": entry["proto_macro"],
            "protocol_name": entry["display_name"],
            "source_file": f"Multiprotocol/{entry['source_file']}" if entry["source_file"] else "Multiprotocol/Multi_Protos.ino",
            "init_function": entry["init_fn"],
            "callback_function": entry["callback_fn"],
            "option_type": entry["option_type"],
            "failsafe_supported": entry["failsafe_supported"],
            "subtype_count": entry["nbr_subtypes"],
            "subtype_names": entry["subtype_names"],
            "features": {k: v.to_dict() for k, v in feats.items()},
        }
        protocols_out.append(proto_record)

        # Expand per-subtype records (protocols with 0 subtypes get 1 default subtype record)
        sub_list = entry["subtype_names"] if entry["subtype_names"] else ["DEFAULT"]
        for sidx, sname in enumerate(sub_list):
            subtypes_out.append(
                {
                    "record_id": f"{entry['proto_macro']}::{sidx}:{sname}",
                    "protocol_id": pid,
                    "protocol_macro": entry["proto_macro"],
                    "protocol_name": entry["display_name"],
                    "subtype_index": sidx,
                    "subtype_name": sname,
                    "source_file": proto_record["source_file"],
                    "rf_chipset": rf_chip,
                    "emulated_chipset": feats["emulated_chipset"].value,
                    "modulation": feats["modulation_phy"].value.get("modulation") if isinstance(feats["modulation_phy"].value, dict) else None,
                    "bitrates_kbps": feats["modulation_phy"].value.get("bitrates_kbps", []) if isinstance(feats["modulation_phy"].value, dict) else [],
                    "packet_lengths_bytes": feats["packet_timing"].value.get("packet_lengths_bytes", []) if isinstance(feats["packet_timing"].value, dict) else [],
                    "periods_us": feats["packet_timing"].value.get("periods_us", []) if isinstance(feats["packet_timing"].value, dict) else [],
                    "bind_freqs_mhz": feats["binding"].value.get("bind_freqs_mhz", []) if isinstance(feats["binding"].value, dict) else [],
                    "freqs_mhz": feats["frequency_hopping"].value.get("freqs_mhz", []) if isinstance(feats["frequency_hopping"].value, dict) else [],
                    "static_addresses_hex": [
                        a["hex"] for a in (feats["addresses"].value.get("static_addresses", []) if isinstance(feats["addresses"].value, dict) else [])
                    ],
                    "whitening_scrambling": feats["whitening_scrambling"].value.get("algorithms", []) if isinstance(feats["whitening_scrambling"].value, dict) else [],
                    "crc_checksum": feats["crc_checksum"].value.get("mechanisms", []) if isinstance(feats["crc_checksum"].value, dict) else [],
                    "telemetry_supported": feats["telemetry"].value.get("supported", False) if isinstance(feats["telemetry"].value, dict) else False,
                }
            )

    summary = {
        "schema_version": DATABASE_SCHEMA_VERSION,
        "upstream_repository": "https://github.com/pascallanger/DIY-Multiprotocol-TX-Module",
        "upstream_commit": commit,
        "protocol_count": len(protocols_out),
        "subtype_record_count": len(subtypes_out),
        "explicit_subtype_count": sum(p["subtype_count"] for p in protocols_out),
        "protocols_by_rf_chipset": dict(sorted(chipset_counts.items())),
        "protocols_by_emulated_chipset": dict(sorted(emulated_counts.items())),
    }

    db = {
        "metadata": summary,
        "protocols": protocols_out,
        "subtypes": subtypes_out,
    }
    return db


def write_database_artifacts(db: Dict[str, Any], out_dir: Path) -> Dict[str, str]:
    """Write deterministic JSON, CSV, and summary files and return their SHA-256 digests."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    json_path = out_dir / "protocol_fingerprints.json"
    summary_path = out_dir / "database_summary.json"
    csv_path = out_dir / "protocol_fingerprints.csv"

    json_bytes = (json.dumps(db, indent=2, sort_keys=True) + "\n").encode("utf-8")
    json_path.write_bytes(json_bytes)

    summary_bytes = (json.dumps(db["metadata"], indent=2, sort_keys=True) + "\n").encode("utf-8")
    summary_path.write_bytes(summary_bytes)

    fieldnames = [
        "record_id",
        "protocol_id",
        "protocol_macro",
        "protocol_name",
        "subtype_index",
        "subtype_name",
        "source_file",
        "rf_chipset",
        "emulated_chipset",
        "modulation",
        "bitrates_kbps",
        "packet_lengths_bytes",
        "periods_us",
        "bind_freqs_mhz",
        "freqs_mhz_count",
        "static_addresses_hex",
        "whitening_scrambling",
        "crc_checksum",
        "telemetry_supported",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames)
        w.writeheader()
        for s in db["subtypes"]:
            w.writerow(
                {
                    "record_id": s["record_id"],
                    "protocol_id": s["protocol_id"],
                    "protocol_macro": s["protocol_macro"],
                    "protocol_name": s["protocol_name"],
                    "subtype_index": s["subtype_index"],
                    "subtype_name": s["subtype_name"],
                    "source_file": s["source_file"],
                    "rf_chipset": s["rf_chipset"],
                    "emulated_chipset": "|".join(s["emulated_chipset"] or []),
                    "modulation": s["modulation"] or "",
                    "bitrates_kbps": "|".join(str(x) for x in s["bitrates_kbps"]),
                    "packet_lengths_bytes": "|".join(str(x) for x in s["packet_lengths_bytes"]),
                    "periods_us": "|".join(str(x) for x in s["periods_us"]),
                    "bind_freqs_mhz": "|".join(str(x) for x in s["bind_freqs_mhz"]),
                    "freqs_mhz_count": len(s["freqs_mhz"]),
                    "static_addresses_hex": "|".join(s["static_addresses_hex"][:6]),
                    "whitening_scrambling": "|".join(s["whitening_scrambling"]),
                    "crc_checksum": "|".join(s["crc_checksum"]),
                    "telemetry_supported": s["telemetry_supported"],
                }
            )

    return {
        "protocol_fingerprints.json": hashlib.sha256(json_path.read_bytes()).hexdigest(),
        "database_summary.json": hashlib.sha256(summary_path.read_bytes()).hexdigest(),
        "protocol_fingerprints.csv": hashlib.sha256(csv_path.read_bytes()).hexdigest(),
    }
