"""Areas 2 and 3 reference: family-hierarchical open-set identification with dependence-safe evidence in bans.

Stage 1  classify_family(): framing family from EXACT check identity (width, polynomial, init, reflection, output XOR,
         byte coverage) plus whitening/FEC state. Plain nRF24 CRC-16 (init 0xFFFF, xorout 0x0000) is never XN297
         (on-air init 0xB5D2 with a length-dependent xorout when scrambled; xorout 0xFFFF when unscrambled), and
         "no whitening" is never XN297 evidence.
Stage 2  score_entries(): every family-compatible entry against the explicit open-set null H_0 (not in the database).
         Missing DB value -> likelihood ratio 1 against H_0 (0 bans). Matched feature f -> e_f = -log10 p0_f, p0_f a
         conservative null match probability. Blocks of physically coupled features -> one value per block
         (Frechet bound: max over the block, or a capped empirical joint). Blocks add (stated independence under H_0).
Decide   decide(): NAMED iff e_top >= tau0 = log10(K_eff * M / alpha) AND e_top - e_second >= margin;
         TIE_GROUP iff the first holds but not the margin; ABSTAIN otherwise. Scores are evidence, never probabilities.
"""
from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Tuple, Union

from period_inference import HarmonicResolution, period_compatibility

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB = os.path.join(HERE, "data", "fingerprint_predictions_85810ab2.json")

N_CHANNELS = 84               # 2400 + 0..83 MHz
F_REUSE = 1e-3                # assumed floor: share of unrelated transmitters reusing any given sync word
DEFAULT_ALPHA = 0.01
DEFAULT_M = 10                # Sperner bound C(5, 2) on minimal qualifying block sets (5 blocks)
DEFAULT_MARGIN = 2.0          # bans between the top entry and the runner-up
MIN_SHARE_SUPPORT = 10        # population-share floor applies when >= 10 other entries predict the feature

BLOCKS = {
    "PHY_FRAMING_BLOCK": ("bitrate", "rf_chip", "framing_family", "check", "whitening", "fec"),
    "LENGTH_BLOCK": ("payload_bytes", "frame_bytes"),
    "SYNC_BLOCK": ("sync_word",),
    "TIMING_CHANNEL_BLOCK": ("packet_period_us", "channels", "bind_channels"),
    "CONTROL_BLOCK": ("inner_check", "control_layout"),
}
FEATURE_BLOCK = {f: b for b, fs in BLOCKS.items() for f in fs}


# ----------------------------------------------------------------------------- Stage 1: exact check identity
@dataclass(frozen=True)
class CheckIdentity:
    width: int
    poly: int
    init: Optional[int]                     # None: not resolved by the measurement
    xorout: Union[int, str, None]           # int, or "XN297_LEN_TABLE" (length-dependent), or None: unresolved
    refin: bool = False
    refout: bool = False
    coverage: str = "address+payload"       # bytes covered, on-air order

    @property
    def resolved(self) -> bool:
        return self.init is not None and self.xorout is not None

    def same_poly(self, other: "CheckIdentity") -> bool:
        return self.width == other.width and self.poly == other.poly


PLAIN_NRF24_CRC16 = CheckIdentity(16, 0x1021, 0xFFFF, 0x0000, coverage="address+payload")
PLAIN_NRF24_ESB_CRC16 = CheckIdentity(16, 0x1021, 0xFFFF, 0x0000, coverage="address+pcf+payload")
PLAIN_NRF24_CRC8 = CheckIdentity(8, 0x07, 0xFF, 0x00, coverage="address+payload")
XN297_UNSCRAMBLED_CRC = CheckIdentity(16, 0x1021, 0xFFFF, 0xFFFF, coverage="address+payload")
XN297_SCRAMBLED_CRC = CheckIdentity(16, 0x1021, 0xB5D2, "XN297_LEN_TABLE", coverage="address+payload")
CC2500_HW_CRC = CheckIdentity(16, 0x8005, 0xFFFF, 0x0000, coverage="length+payload")
SSV7241_CRC = CheckIdentity(16, 0x1021, 0x3C18, 0x0000, coverage="address+payload")

FAMILY_CHECKS: Dict[str, Tuple[CheckIdentity, ...]] = {
    "plain_nrf24_shockburst": (PLAIN_NRF24_CRC16, PLAIN_NRF24_ESB_CRC16, PLAIN_NRF24_CRC8),
    "xn297_unscrambled": (XN297_UNSCRAMBLED_CRC,),
    "xn297_scrambled": (XN297_SCRAMBLED_CRC,),
    "cc2500_packet": (CC2500_HW_CRC,),
    "other_ssv7241": (SSV7241_CRC,),
}
# DB check mechanism -> the exact identities it denotes (None: software / application check, no frame identity)
MECHANISM_IDENTITY: Dict[str, Optional[Tuple[CheckIdentity, ...]]] = {
    "NRF24_HW_CRC16_CCITT": (PLAIN_NRF24_CRC16, PLAIN_NRF24_ESB_CRC16),
    "NRF24_HW_CRC8": (PLAIN_NRF24_CRC8,),
    "XN297_CRC16_CCITT_0x1021": (XN297_SCRAMBLED_CRC, XN297_UNSCRAMBLED_CRC),
    "CC2500_HW_CRC16_0x8005": (CC2500_HW_CRC,),
    "SSV7241_CRC16_CCITT_INIT_0x3C18": (SSV7241_CRC,),
    "SOFTWARE_CRC": None, "APP_SUM8_CHECKSUM": None, "APP_XOR8_CHECKSUM": None, "NONE_OR_HW_DEFAULT": None,
}
INNER_CHECK = {"APP_SUM8_CHECKSUM": "sum8", "APP_XOR8_CHECKSUM": "xor8"}
FAMILY_RATES = {"plain_nrf24_shockburst": (250_000, 1_000_000, 2_000_000),
                "xn297_scrambled": (250_000, 1_000_000, 2_000_000),
                "xn297_unscrambled": (250_000, 1_000_000, 2_000_000)}
FAMILY_MAX_RATE = {"cc2500_packet": 500_000}
ALL_FAMILIES = ("plain_nrf24_shockburst", "xn297_scrambled", "xn297_unscrambled", "cc2500_packet", "a7105_packet",
                "cyrf6936_packet", "other_rf2500", "other_hs6200", "other_ssv7241", "other_lt8900", "other_sx1276_lora")
UNKNOWN_FAMILY = "unknown_family"


def rate_tolerance(r: float) -> float:
    """instrument-resolution tolerance on a cited bit rate: max(0.15 %, 150 bit/s)"""
    return max(0.0015 * r, 150.0)


def rate_matches(obs: Tuple[float, float], cited: float) -> bool:
    t = rate_tolerance(cited)
    return obs[0] <= cited + t and obs[1] >= cited - t


@dataclass
class FamilyResult:
    allowed: Dict[str, str]          # family -> "exact" | "ambiguous" | "software_check_only"
    exact: bool
    basis: List[str]

    def admits(self, families: Sequence[str]) -> Tuple[bool, str]:
        if not families:
            return True, "family_ambiguous_entry"
        for f in families:
            if f in self.allowed:
                return True, self.allowed[f]
        return False, "family_excluded"


def classify_family(check: Optional[CheckIdentity] = None, whitening: Optional[str] = None,
                    fec: Optional[str] = None, rate_bps: Optional[Tuple[float, float]] = None) -> FamilyResult:
    basis: List[str] = []
    fams = set(ALL_FAMILIES)
    if rate_bps is not None:
        keep = set()
        for f in fams:
            if f in FAMILY_RATES and not any(rate_matches(rate_bps, r) for r in FAMILY_RATES[f]):
                continue
            if f in FAMILY_MAX_RATE and rate_bps[0] > FAMILY_MAX_RATE[f] + rate_tolerance(FAMILY_MAX_RATE[f]):
                continue
            keep.add(f)
        basis.append("rate gate kept %d families" % len(keep))
        fams = keep
    if fec == "TI_CONV_FEC" or whitening == "PN9":
        fams &= {"cc2500_packet"}
        basis.append("TI FEC / PN9 whitening: CC2500 packet engine")
    if whitening == "XN297_LFSR":
        fams &= {"xn297_scrambled"}
        basis.append("XN297 LFSR descrambling validated")
    # whitening == "NONE" is deliberately not used: plain nRF24, unscrambled XN297 and CC2500 without PN9 all send it
    allowed: Dict[str, str] = {}
    exact = False
    if check is not None and check.resolved:
        hits = {f for f, ids in FAMILY_CHECKS.items() if f in fams and check in ids}
        if hits:
            allowed = {f: "exact" for f in sorted(hits)}
            exact = True
            basis.append("exact check identity -> %s" % ",".join(sorted(hits)))
        else:
            # a resolved check that is no family's hardware check: an unknown family, or a software check sent by a
            # transmitter whose framing family is otherwise consistent (only software-check entries may remain)
            allowed = {UNKNOWN_FAMILY: "exact"}
            allowed.update({f: "software_check_only" for f in sorted(fams)})
            basis.append("resolved check matches no hardware identity: unknown family or software check")
    elif check is not None:
        hits = {f for f, ids in FAMILY_CHECKS.items() if f in fams and any(check.same_poly(i) for i in ids)}
        allowed = {f: "ambiguous" for f in sorted(hits)}
        allowed[UNKNOWN_FAMILY] = "ambiguous"
        allowed.update({f: "software_check_only" for f in sorted(fams - hits)})
        basis.append("polynomial only (init/xorout unresolved): family ambiguous among %s" % ",".join(sorted(hits)))
    else:
        allowed = {f: "ambiguous" for f in sorted(fams)}
        allowed[UNKNOWN_FAMILY] = "ambiguous"
        basis.append("no check measured")
    return FamilyResult(allowed, exact, basis)


# ----------------------------------------------------------------------------- sync word
def _bits(h: str) -> str:
    h = h.lower().replace("0x", "")
    return "".join(format(int(c, 16), "04b") for c in h)


def effective_bits(word_hex: str) -> int:
    """length of the shortest unit the word is an exact repetition of (7d7d -> 8, aaaa -> 2, 2c6e -> 16): repeated
    structure carries no extra bits"""
    b = _bits(word_hex)
    for p in range(1, len(b) + 1):
        if len(b) % p == 0 and b == b[:p] * (len(b) // p):
            return p
    return len(b)


def _is_preamble(bits: str) -> bool:
    return len(bits) >= 2 and all(bits[i] != bits[i + 1] for i in range(len(bits) - 1))


@dataclass
class SyncCompare:
    status: str            # MATCH_EXACT | MATCH_PREAMBLE_REANCHOR | MATCH_REPEATED_SYNC | SUFFIX_COLLISION | MISMATCH | NOT_COMPARABLE
    p0: float
    evidence_bans: float
    is_contradiction: bool


def compare_sync(obs_hex: str, db_hex: str, alignment_uncertainty_bits: int = 0, f_reuse: float = F_REUSE) -> SyncCompare:
    """Re-anchoring rule. With a DB word q shorter than the observed word o, q must equal the tail of o (the bits next
    to the payload) AND the bits in front must be the predicted preamble (alternating) or a repetition of q (CC2500
    30/32 repeated-sync modes). Anything else is a suffix collision: a CC2500 link with a 16-bit sync sends preamble
    in front of it, so arbitrary bits contradict the entry when the alignment is certain."""
    o, q = _bits(obs_hex), _bits(db_hex)
    p0 = max(2.0 ** -effective_bits(db_hex), f_reuse)
    if len(q) > len(o):
        return SyncCompare("NOT_COMPARABLE", 1.0, 0.0, False)
    shifts = [0] if alignment_uncertainty_bits <= 0 else list(range(-alignment_uncertainty_bits, alignment_uncertainty_bits + 1))
    penalty = math.log10(len(shifts))
    for s in shifts:
        end = len(o) - s if s >= 0 else len(o) + s
        if end - len(q) < 0 or end > len(o):
            continue
        if o[end - len(q):end] != q:
            continue
        prefix = o[:end - len(q)]
        e = max(0.0, -math.log10(p0) - penalty)
        if prefix == "":
            return SyncCompare("MATCH_EXACT", p0, round(e, 4), False)
        if _is_preamble(prefix):
            return SyncCompare("MATCH_PREAMBLE_REANCHOR", p0, round(e, 4), False)
        rep = q * (len(prefix) // len(q) + 2)
        if rep.endswith(prefix):
            return SyncCompare("MATCH_REPEATED_SYNC", p0, round(e, 4), False)
        return SyncCompare("SUFFIX_COLLISION", p0, 0.0, alignment_uncertainty_bits == 0)
    return SyncCompare("MISMATCH", p0, 0.0, True)


# ----------------------------------------------------------------------------- channels
def hypergeom_subset_p0(k: int, table_in_scan: int, n_scan: int) -> float:
    """P(all k distinct observed channels fall inside a table of size n | k channels uniform from n_scan)."""
    if k == 0 or table_in_scan < k:
        return 1.0 if k == 0 else 0.0
    return math.comb(table_in_scan, k) / math.comb(n_scan, k)


def _kf606_predicate(chs: Sequence[int]) -> bool:
    s = sorted(chs)
    return len(s) == 2 and s[1] - s[0] == 3 and 9 <= s[0] <= 72


TX_ID_DERIVATION_PREDICATES = {
    # Multiprotocol/KF606_ccnrf.ino L87-L89 @ 85810ab2: ch0 = (id & 0x3F) + 9, ch1 = ch0 + 3 (64 admissible pairs)
    "KF606": {"predicate": _kf606_predicate, "admissible_sets": 64, "set_size": 2},
}


# ----------------------------------------------------------------------------- observation
@dataclass
class Observation:
    rate_bps: Optional[Tuple[float, float]] = None
    check: Optional[CheckIdentity] = None
    whitening: Optional[str] = None            # "NONE" | "XN297_LFSR" | "PN9"
    fec: Optional[str] = None                  # "NONE" | "TI_CONV_FEC"
    rf_chip: Optional[str] = None
    payload_bytes: Optional[int] = None
    frame_bytes: Optional[int] = None
    sync_hex: Optional[str] = None
    sync_alignment_uncertainty_bits: int = 0
    revisit_us: Optional[Tuple[float, float]] = None
    harmonic: Optional[HarmonicResolution] = None
    channels: Optional[List[int]] = None       # channel numbers (MHz - 2400)
    channels_scanned: bool = False             # True: a hypothesis-independent scan of n_scan channels found them
    n_scan: int = N_CHANNELS
    bind_channels: Optional[List[int]] = None
    inner_check: Optional[str] = None          # "sum8" | "xor8" found inside the payload


# ----------------------------------------------------------------------------- database
@dataclass
class Entry:
    name: str
    families: List[str]
    pred: dict
    table_class: Optional[str] = None


def load_db(path: str = DEFAULT_DB) -> List[Entry]:
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    return [Entry(p["name"], list(p["families"]), dict(p["predictions"]), p.get("channel_table_class"))
            for p in d["protocols"]]


# ----------------------------------------------------------------------------- per-feature comparison
SUPPORT, CONTRA, NEUTRAL = "support", "contradiction", "neutral"


def _compare(entry: Entry, feat: str, obs: Observation, fam: Optional[FamilyResult] = None):
    """-> (outcome, p0 or None, note). p0 is only returned by features with an analytic null (sync, period,
    channels); the others use the population share computed by score_entries()."""
    p = entry.pred
    if feat == "bitrate":
        if obs.rate_bps is None or "bitrate_bps" not in p:
            return None
        return (SUPPORT if any(rate_matches(obs.rate_bps, r) for r in p["bitrate_bps"]) else CONTRA), None, ""
    if feat == "framing_family":
        if fam is None or not entry.families:
            return None
        ok = [f for f in entry.families if fam.allowed.get(f) == "exact"]
        return (SUPPORT, None, "exact family") if ok else None
    if feat == "check":
        if obs.check is None or "check_mechanisms" not in p:
            return None
        ids = [MECHANISM_IDENTITY.get(m) for m in p["check_mechanisms"]]
        hw = [i for grp in ids if grp for i in grp]
        soft = any(g is None for g in ids)
        if obs.check.resolved:
            if obs.check in hw:
                return SUPPORT, None, "exact identity"
            if hw and not soft:
                return CONTRA, None, "different exact identity"
            return None
        if any(obs.check.same_poly(i) for i in hw):
            return None          # polynomial only: not an identification
        return (CONTRA, None, "different polynomial") if hw and not soft else None
    if feat == "whitening":
        if obs.whitening is None or "whitening" not in p:
            return None
        w = set(p["whitening"])
        if obs.whitening == "XN297_LFSR":
            return (SUPPORT, None, "") if "XN297_LFSR_X7_X3_1_SEED_0x71" in w else (CONTRA, None, "")
        if obs.whitening == "NONE":
            return (CONTRA, None, "every cited mode scrambles") if "XN297_UNSCRAMBLED" not in w else None
        if obs.whitening == "PN9":
            return (CONTRA, None, "") if w else None
        return None
    if feat == "fec":
        if obs.fec is None or "fec" not in p:
            return None
        if set(p["fec"]) & {"CYRF_DSSS_SPREADING", "RF2500_4X_REDUNDANT_FEC"}:
            return CONTRA, None, "demodulated without de-spreading / RF2500 decoding"
        return None
    if feat == "rf_chip":
        if obs.rf_chip is None or "rf_chip" not in p:
            return None
        ok = obs.rf_chip in p["rf_chip"].split("_OR_")
        return (SUPPORT if ok else CONTRA), None, ""
    if feat == "payload_bytes":
        if obs.payload_bytes is None or "payload_bytes" not in p:
            return None
        return (SUPPORT if obs.payload_bytes in p["payload_bytes"] else CONTRA), None, ""
    if feat == "frame_bytes":
        if obs.frame_bytes is None or "payload_bytes" not in p:
            return None
        if any(abs(obs.frame_bytes - b) <= 1 for b in p["payload_bytes"]):
            return SUPPORT, None, "same DB field as payload_bytes"
        return None
    if feat == "sync_word":
        if obs.sync_hex is None or "sync_word_hex" not in p:
            return None
        sc = compare_sync(obs.sync_hex, p["sync_word_hex"], obs.sync_alignment_uncertainty_bits)
        if sc.status.startswith("MATCH"):
            return SUPPORT, sc.p0, sc.status
        if sc.is_contradiction:
            return CONTRA, None, sc.status
        return None
    if feat == "packet_period_us":
        if obs.revisit_us is None or obs.harmonic is None or "packet_period_us" not in p:
            return None
        pc = period_compatibility(obs.revisit_us, obs.harmonic, p["packet_period_us"])
        if pc.is_contradiction:
            return CONTRA, None, pc.status
        return SUPPORT, pc.p0, pc.status
    if feat == "channels":
        if not obs.channels:
            return None
        pred = TX_ID_DERIVATION_PREDICATES.get(entry.name)
        if pred is not None and entry.table_class == "TX_ID_DERIVED":
            if pred["predicate"](obs.channels):
                k = len(set(obs.channels))
                p0 = pred["admissible_sets"] / math.comb(obs.n_scan, k) if obs.channels_scanned else 1.0
                return SUPPORT, max(p0, 1e-6), "TX-ID derivation predicate"
            return None
        if "channels_mhz" not in p:
            return None
        table = {int(round(m - 2400)) for m in p["channels_mhz"]}
        obs_set = set(obs.channels)
        inside = obs_set <= table
        cls = entry.table_class or "PARTIAL_EXAMPLE"
        if inside:
            p0 = hypergeom_subset_p0(len(obs_set), len(table), obs.n_scan) if obs.channels_scanned else 1.0
            return SUPPORT, max(p0, 1e-6), cls
        if cls == "FIXED_CONSTANT":
            return CONTRA, None, "observed channel outside a fixed table"
        return None              # TX_ID_DERIVED / PARTIAL_EXAMPLE: per-device channels are not a contradiction
    if feat == "bind_channels":
        if not obs.bind_channels or "bind_channels_mhz" not in p:
            return None
        table = {int(round(m - 2400)) for m in p["bind_channels_mhz"]}
        if set(obs.bind_channels) & table:
            p0 = len(table) / obs.n_scan if obs.channels_scanned else 1.0
            return SUPPORT, p0, ""
        return None              # a transmitter need not be binding: never a contradiction
    if feat == "inner_check":
        if obs.inner_check is None or "check_mechanisms" not in p:
            return None
        inner = {INNER_CHECK[m] for m in p["check_mechanisms"] if m in INNER_CHECK}
        return (SUPPORT, None, "") if obs.inner_check in inner else None
    return None


ALL_FEATURES = tuple(f for fs in BLOCKS.values() for f in fs)

FEATURE_DB_KEY = {"bitrate": "bitrate_bps", "check": "check_mechanisms", "whitening": "whitening", "fec": "fec",
                  "rf_chip": "rf_chip", "payload_bytes": "payload_bytes", "frame_bytes": "payload_bytes",
                  "sync_word": "sync_word_hex", "packet_period_us": "packet_period_us", "channels": "channels_mhz",
                  "bind_channels": "bind_channels_mhz", "inner_check": "check_mechanisms"}


def _predicts(entry: Entry, feat: str) -> bool:
    if feat == "framing_family":
        return bool(entry.families)
    if feat == "channels" and entry.name in TX_ID_DERIVATION_PREDICATES:
        return True
    if feat == "inner_check":
        return any(m in INNER_CHECK for m in entry.pred.get("check_mechanisms", []))
    return FEATURE_DB_KEY.get(feat, "") in entry.pred


@dataclass
class EntryScore:
    name: str
    status: str                                     # CANDIDATE | CONTRADICTED | FAMILY_EXCLUDED | NO_COMPARABLE
    evidence_bans: float = 0.0
    blocks: Dict[str, float] = field(default_factory=dict)
    features: Dict[str, dict] = field(default_factory=dict)
    contradictions: List[str] = field(default_factory=list)
    family_admission: str = ""


def score_entries(obs: Observation, db: Sequence[Entry], *, block_policy: str = "frechet",
                  joint_min_support: int = 20, fam: Optional[FamilyResult] = None) -> Tuple[List[EntryScore], int, FamilyResult]:
    """Returns (scores, K_eff, family result). K_eff counts entries with >= 1 comparable feature BEFORE the family gate
    (the gate is data-dependent; counting after it would understate the look-elsewhere set)."""
    if fam is None:
        fam = classify_family(obs.check, obs.whitening, obs.fec, obs.rate_bps)
    raw: Dict[str, Dict[str, tuple]] = {}
    for e in db:
        raw[e.name] = {}
        for f in ALL_FEATURES:
            r = _compare(e, f, obs, fam)
            if r is not None and r[0] in (SUPPORT, CONTRA):
                raw[e.name][f] = r
    k_eff = sum(1 for e in db if raw[e.name])
    # population shares for features without an analytic null: (1 + #others matching) / (1 + #others comparable)
    match_count = {f: sum(1 for e in db if raw[e.name].get(f, (None,))[0] == SUPPORT) for f in ALL_FEATURES}
    # denominator: entries whose DB record PREDICTS the feature (a neutral outcome still counts as a prediction)
    comp_count = {f: sum(1 for e in db if f in raw[e.name] or _predicts(e, f)) for f in ALL_FEATURES}
    out: List[EntryScore] = []
    for e in db:
        sc = EntryScore(e.name, "CANDIDATE")
        ok, how = fam.admits(e.families)
        sc.family_admission = how
        r = raw[e.name]
        if not ok:
            sc.status = "FAMILY_EXCLUDED"
            out.append(sc)
            continue
        if how == "software_check_only":
            hw = [m for m in e.pred.get("check_mechanisms", []) if MECHANISM_IDENTITY.get(m)]
            if hw and not any(MECHANISM_IDENTITY.get(m) is None for m in e.pred.get("check_mechanisms", [])):
                sc.status = "FAMILY_EXCLUDED"
                sc.family_admission = "hardware check entry; observed check is no hardware identity"
                out.append(sc)
                continue
        con = [f for f, v in r.items() if v[0] == CONTRA]
        if con:
            sc.status = "CONTRADICTED"
            sc.contradictions = ["%s (%s)" % (f, r[f][2]) for f in sorted(con)]
            out.append(sc)
            continue
        if not r:
            sc.status = "NO_COMPARABLE"
        for f, (outc, p0, note) in sorted(r.items()):
            if p0 is None and f == "framing_family":
                # share of OTHER entries with a stated family that sit in an exactly identified family (+1 smoothing)
                with_fam = [x for x in db if x.families and x.name != e.name]
                exact_fam = [x for x in with_fam if any(fam.allowed.get(g) == "exact" for g in x.families)]
                p0 = (1 + len(exact_fam)) / (1 + len(with_fam))
            else:
                share = (1 + match_count[f] - 1) / (1 + comp_count[f] - 1)    # leave-one-out share incl. +1 smoothing
                if p0 is None:
                    p0 = share
                elif comp_count[f] - 1 >= MIN_SHARE_SUPPORT:
                    # an analytic null (uniform channels, log-uniform periods) ignores reuse between transmitters
                    # (copied tables, common periods): the population share is a floor on the null match probability
                    p0 = max(p0, share)
            sc.features[f] = {"outcome": outc, "p0": float("%.6g" % p0), "bans": round(-math.log10(p0), 4), "note": note}
        for b, fs in BLOCKS.items():
            vals = [sc.features[f]["bans"] for f in fs if f in sc.features]
            if not vals:
                continue
            eb = max(vals)
            if block_policy == "joint" and len(vals) > 1:
                matched = [f for f in fs if f in sc.features and f not in ("sync_word", "packet_period_us", "channels", "bind_channels")]
                if len(matched) > 1:
                    others = [x for x in db if x.name != e.name and all(f in raw[x.name] for f in matched)]
                    if len(others) >= joint_min_support:
                        both = sum(1 for x in others if all(raw[x.name][f][0] == SUPPORT for f in matched))
                        ej = -math.log10((1 + both) / (1 + len(others)))
                        eb = max(eb, min(ej, sum(vals)))         # never more than independence would give
            sc.blocks[b] = round(eb, 4)
        sc.evidence_bans = round(sum(sc.blocks.values()), 4)
        out.append(sc)
    return out, k_eff, fam


@dataclass
class Decision:
    tier: str                         # NAMED | TIE_GROUP | ABSTAIN
    named: Optional[str]
    tie_group: List[str]
    tau0_bans: float
    margin_bans: float
    k_eff: int
    alpha: float
    m_sets: int
    top: List[Tuple[str, float]]
    family: FamilyResult
    reason: str
    contract: str = ("evidence scores are log10 Bayes-factor bounds against the not-in-database alternative (bans); "
                     "they are NOT probabilities and carry no calibration")


def tau0(k_eff: int, alpha: float = DEFAULT_ALPHA, m_sets: int = DEFAULT_M) -> float:
    return math.log10(max(1, k_eff) * m_sets / alpha)


def decide(obs: Observation, db: Sequence[Entry], *, alpha: float = DEFAULT_ALPHA, m_sets: int = DEFAULT_M,
           margin: float = DEFAULT_MARGIN, block_policy: str = "frechet") -> Tuple[Decision, List[EntryScore]]:
    scores, k_eff, fam = score_entries(obs, db, block_policy=block_policy)
    cands = sorted([s for s in scores if s.status == "CANDIDATE" and s.evidence_bans > 0],
                   key=lambda s: (-s.evidence_bans, s.name))
    t0 = tau0(k_eff, alpha, m_sets)
    top = [(s.name, s.evidence_bans) for s in cands[:5]]
    if not cands:
        return Decision("ABSTAIN", None, [], round(t0, 4), margin, k_eff, alpha, m_sets, top, fam,
                        "no family-compatible, uncontradicted entry carries evidence against H_0"), scores
    e1 = cands[0].evidence_bans
    e2 = cands[1].evidence_bans if len(cands) > 1 else 0.0
    if e1 < t0:
        return Decision("ABSTAIN", None, [], round(t0, 4), margin, k_eff, alpha, m_sets, top, fam,
                        "top evidence %.2f bans below tau0 %.2f bans: H_0 (not in database) not excluded" % (e1, t0)), scores
    if e1 - e2 >= margin:
        return Decision("NAMED", cands[0].name, [], round(t0, 4), margin, k_eff, alpha, m_sets, top, fam,
                        "e_top %.2f >= tau0 %.2f and margin %.2f >= %.2f" % (e1, t0, e1 - e2, margin)), scores
    group = [s.name for s in cands if s.evidence_bans >= e1 - margin]
    return Decision("TIE_GROUP", None, group, round(t0, 4), margin, k_eff, alpha, m_sets, top, fam,
                    "e_top %.2f >= tau0 %.2f but margin %.2f < %.2f" % (e1, t0, e1 - e2, margin)), scores


# ----------------------------------------------------------------------------- emulated observation of an entry (reference evaluation only)
def ideal_observation(entry: Entry, *, scanned_channels: bool = True) -> Observation:
    """Best-case emulator/simulated observation of what an entry's CONFIRMED values predict (first value of each list,
    L resolved = 1). Used by the leave-one-out open-set reference test; never a recording."""
    from period_inference import HarmonicResolution as HR
    p = entry.pred
    o = Observation()
    if "bitrate_bps" in p:
        r = p["bitrate_bps"][0]
        o.rate_bps = (r - 50.0, r + 50.0)
    for m in p.get("check_mechanisms", []):
        ids = MECHANISM_IDENTITY.get(m)
        if ids:
            fam_pref = [i for i in ids if any(i in FAMILY_CHECKS.get(f, ()) for f in entry.families)]
            o.check = (fam_pref or list(ids))[0]
            break
        if m in INNER_CHECK:
            o.inner_check = INNER_CHECK[m]
    if "xn297_scrambled" in entry.families and o.check == XN297_SCRAMBLED_CRC:
        o.whitening = "XN297_LFSR"
    if "payload_bytes" in p:
        o.payload_bytes = p["payload_bytes"][0]
    if "sync_word_hex" in p:
        o.sync_hex = p["sync_word_hex"]
    if "packet_period_us" in p:
        t = float(p["packet_period_us"][0])
        o.revisit_us = (t - 5.0, t + 5.0)
        o.harmonic = HR("RESOLVED", [1], "emulated: L = 1", {1: o.revisit_us})
    if "channels_mhz" in p and len(p["channels_mhz"]) >= 2:
        o.channels = [int(round(m - 2400)) for m in p["channels_mhz"]]
        o.channels_scanned = scanned_channels
    if "rf_chip" in p and p["rf_chip"] in ("CC2500",) and o.check == CC2500_HW_CRC:
        o.rf_chip = "CC2500"
    return o


# ----------------------------------------------------------------------------- exact check identity on decoded on-air bytes
def crc16(data: bytes, poly: int, init: int, width: int = 16) -> int:
    """MSB-first, non-reflected CRC (nRF24 / CC2500 / XN297 on-air convention)."""
    mask = (1 << width) - 1
    top = 1 << (width - 1)
    crc = init & mask
    for byte in data:
        for i in range(7, -1, -1):
            bit = (byte >> i) & 1
            fb = ((crc & top) != 0) ^ bit
            crc = (crc << 1) & mask
            if fb:
                crc ^= poly
    return crc


def xn297_crc_xorout(scramble: bool, bits: int) -> int:
    """Port of XN297_crc_xorout() (Multiprotocol/XN297_EMU.ino L48-L67 @ 85810ab2): the output XOR that turns a CRC
    from 0xB5D2 over the on-air bits into the transmitted XN297 CRC, for 'bits' covered bits."""
    xorout = 0xFFFF ^ 0xB5D2
    lfsr = 0x71
    for i in range(bits + 16):
        s = (lfsr >> 6) & 1 if scramble else 0
        lfsr = ((lfsr << 1) | (((lfsr >> 6) ^ (lfsr >> 2)) & 1)) & 0x7F
        if i < bits:
            if ((xorout >> 15) & 1) ^ s:
                xorout = ((xorout << 1) ^ 0x1021) & 0xFFFF
            else:
                xorout = (xorout << 1) & 0xFFFF
        else:
            xorout ^= (s << (bits + 15 - i)) & 0xFFFF
    return (~xorout) & 0xFFFF


def xn297_scramble_bytes(n: int) -> bytes:
    """x^7 + x^3 + 1, seed 0x71, MSB first (E3 B1 4B EA 85 ...), as XN297_scramble_byte() emits it."""
    lfsr, out = 0x71, []
    for _ in range(n):
        b = 0
        for _ in range(8):
            s = (lfsr >> 6) & 1
            lfsr = ((lfsr << 1) | (((lfsr >> 6) ^ (lfsr >> 2)) & 1)) & 0x7F
            b = (b << 1) | s
        out.append(b)
    return bytes(out)


def identity_verifies(covered: bytes, crc_bytes: bytes, ident: CheckIdentity) -> bool:
    """Does a frame's transmitted check equal ident applied to the covered on-air bytes? (16-bit identities)"""
    if not ident.resolved or ident.width != 16 or len(crc_bytes) != 2:
        return False
    c = crc16(covered, ident.poly, ident.init)
    if ident.xorout == "XN297_LEN_TABLE":
        c ^= xn297_crc_xorout(True, 8 * len(covered))
    else:
        c ^= int(ident.xorout)
    return c == int.from_bytes(crc_bytes, "big")


def resolve_identity(frames: Sequence[Tuple[bytes, bytes]],
                     catalogue: Sequence[CheckIdentity] = (PLAIN_NRF24_CRC16, XN297_UNSCRAMBLED_CRC,
                                                           XN297_SCRAMBLED_CRC, CC2500_HW_CRC, SSV7241_CRC),
                     min_frames: int = 8) -> Optional[CheckIdentity]:
    """The single catalogue identity that verifies EVERY distinct frame (>= min_frames with a varying payload), else None."""
    distinct = sorted(set(frames))
    if len(distinct) < min_frames or len({c for c, _ in distinct}) < 3:
        return None
    hits = [i for i in catalogue if all(identity_verifies(c, k, i) for c, k in distinct)]
    return hits[0] if len(hits) == 1 else None


def emulate_plain_nrf24(address: bytes, payload: bytes) -> Tuple[bytes, bytes]:
    """emulator/simulated: nRF24L01 Enhanced/plain ShockBurst without PCF, CRC-16 0x1021 init 0xFFFF, no xorout."""
    cov = address + payload
    return cov, crc16(cov, 0x1021, 0xFFFF).to_bytes(2, "big")


def emulate_xn297(address: bytes, payload: bytes, scramble: bool) -> Tuple[bytes, bytes]:
    """emulator/simulated port of XN297_WritePayload() (XN297_EMU.ino L274-L300 @ 85810ab2): CRC from 0xFFFF over the
    unscrambled address (reversed byte order) and bit-reversed payload; bytes sent scrambled; CRC = ~crc ^ scramble bits."""
    rev = lambda b: int("{:08b}".format(b)[::-1], 2)
    plain = bytes(reversed(address)) + bytes(rev(b) for b in payload)
    stream = xn297_scramble_bytes(len(plain) + 2) if scramble else bytes(len(plain) + 2)
    on_air = bytes(b ^ s for b, s in zip(plain, stream))
    crc = (~crc16(plain, 0x1021, 0xFFFF)) & 0xFFFF
    crc ^= (stream[len(plain)] << 8) | stream[len(plain) + 1]
    return on_air, crc.to_bytes(2, "big")


# ----------------------------------------------------------------------------- Area 3: finite-sample bounds and calibration contract
def wilson_interval(k: int, n: int, z: float = 1.959963984540054) -> Tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def _binom_cdf(k: int, n: int, p: float) -> float:
    if p <= 0:
        return 1.0
    if p >= 1:
        return 1.0 if k >= n else 0.0
    return sum(math.exp(math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * math.log(p)
                        + (n - i) * math.log1p(-p)) for i in range(0, k + 1))


def clopper_pearson_interval(k: int, n: int, conf: float = 0.95) -> Tuple[float, float]:
    """Exact binomial interval by bisection on the binomial CDF (stdlib only)."""
    a = (1 - conf) / 2

    def bisect(f, lo=0.0, hi=1.0):
        for _ in range(200):
            mid = (lo + hi) / 2
            if f(mid):
                hi = mid
            else:
                lo = mid
        return (lo + hi) / 2
    lower = 0.0 if k == 0 else bisect(lambda p: 1 - _binom_cdf(k - 1, n, p) >= a)
    upper = 1.0 if k == n else bisect(lambda p: _binom_cdf(k, n, p) <= a)
    return (lower, upper)


def expected_calibration_error(probs: Sequence[float], outcomes: Sequence[int], bins: int = 10) -> float:
    n = len(probs)
    if n == 0:
        return 1.0
    tot = 0.0
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        idx = [i for i, p in enumerate(probs) if (lo <= p < hi) or (b == bins - 1 and p == 1.0)]
        if idx:
            conf = sum(probs[i] for i in idx) / len(idx)
            acc = sum(outcomes[i] for i in idx) / len(idx)
            tot += len(idx) / n * abs(conf - acc)
    return tot


def decisions_under_monotone_transform(scores: Sequence[float], threshold: float, g) -> Tuple[List[bool], List[bool]]:
    """A clamp or multiplier g applied to a score before a threshold changes nothing but the operating point:
    {g(s) >= g(t)} == {s >= t} for strictly increasing g; the ROC curve (and the false-ID rate at matched TPR) is fixed."""
    return [s >= threshold for s in scores], [g(s) >= g(threshold) for s in scores]
