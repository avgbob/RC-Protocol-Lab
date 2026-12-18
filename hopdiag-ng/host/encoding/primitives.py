"""HOPDIAG-NG generalized encoding primitives (host side, pure Python, no protocol constants).

Every stage is a parameterised, protocol-independent building block. Where a validated implementation already exists
it is REUSED, not rewritten: the convolutional code, 4x4 interleaver, PN9 generator and CRC routine come from Grok's
hopdiag_fingerprints package (RC-Protocol-Lab 7523828, vendored unmodified in host/third_party). This module only
composes them into a configurable pipeline and adds the generic field packing a profile needs.

Pipeline (each step optional and parameterised by a profile, see encoding/profiles):
  plaintext fields -> inner check (CRC-16, any poly/init/reflection, stored at configurable byte positions)
                   -> outer check over (covered prefix + plaintext) appended
                   -> rate-1/2 K=3 convolutional code (generators configurable)
                   -> 4x4 bit-matrix interleaving
                   -> PN9 whitening (optionally bit-reversed)
                   -> preamble + address/sync + coded block (the on-air bit string)
The decoder for the same pipeline is Grok's decode_cc2500_fec_interleaved, used for round-trip checks.
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from typing import Optional, Sequence

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "third_party")]
from hopdiag_fingerprints.decoders.bitstream import bit_reverse_bytes, bits_to_bytes, bytes_to_bits  # noqa: E402
from hopdiag_fingerprints.decoders.cc2500_a7105_cyrf import cc2500_pn9_stream  # noqa: E402
from hopdiag_fingerprints.decoders.cc2500_fec import (conv_encode_k3, decode_cc2500_fec_interleaved,  # noqa: E402
                                                       interleave_4x4)
from hopdiag_fingerprints.decoders.checksums import crc16  # noqa: E402


@dataclass(frozen=True)
class CrcSpec:
    poly: int
    init: int
    reflected: bool = False
    xorout: int = 0

    def __call__(self, data: bytes) -> int:
        return crc16(data, poly=self.poly, init=self.init, xorout=self.xorout, refin=self.reflected,
                     refout=self.reflected)


@dataclass(frozen=True)
class InnerCheck:
    """CRC over plaintext[cover_from:cover_to], stored as (high byte at hi_pos, low byte at lo_pos)"""
    crc: CrcSpec
    cover_from: int
    cover_to: int
    hi_pos: int
    lo_pos: int


@dataclass(frozen=True)
class FramingSpec:
    preamble: bytes
    address: bytes                       # on-air address / sync bytes preceding the coded block
    outer: CrcSpec
    outer_covers_address: bool = True
    inner: Optional[InnerCheck] = None
    conv_g0: int = 0b111
    conv_g1: int = 0b101
    pn9_bit_reversed: bool = True


def pn9(nbytes: int, bit_reversed: bool) -> bytes:
    s = cc2500_pn9_stream(nbytes)
    return bit_reverse_bytes(s) if bit_reversed else s


def apply_inner(pt: bytearray, inner: Optional[InnerCheck]) -> bytearray:
    if inner is None:
        return pt
    c = inner.crc(bytes(pt[inner.cover_from:inner.cover_to]))
    pt[inner.hi_pos] = (c >> 8) & 0xFF
    pt[inner.lo_pos] = c & 0xFF
    return pt


def add_outer(pt: bytes, spec: FramingSpec) -> bytes:
    c = spec.outer((spec.address if spec.outer_covers_address else b"") + pt)
    return pt + bytes([(c >> 8) & 0xFF, c & 0xFF])


def fec_interleave_whiten(block: bytes, spec: FramingSpec) -> dict:
    """returns every intermediate stage (for byte-for-byte checks of each one)"""
    coded_bits = conv_encode_k3(block, g0=spec.conv_g0, g1=spec.conv_g1)
    inter = bits_to_bytes(interleave_4x4(coded_bits))
    whitened = bytes(a ^ b for a, b in zip(inter, pn9(len(inter), spec.pn9_bit_reversed)))
    return {"interleaved_unwhitened": inter, "whitened": whitened}


def encode_frame(payload: bytes, spec: FramingSpec) -> dict:
    """payload: plaintext without the outer CRC (inner-check bytes may hold anything; they are computed).
    Returns plaintext (with inner + outer checks), interleaved, whitened coded block and full on-air bytes."""
    pt = bytes(apply_inner(bytearray(payload), spec.inner))
    full_pt = add_outer(pt, spec)
    st = fec_interleave_whiten(full_pt, spec)
    return {"plaintext": full_pt, "interleaved_unwhitened": st["interleaved_unwhitened"],
            "whitened": st["whitened"], "on_air": spec.preamble + spec.address + st["whitened"]}


def decode_block(coded: bytes, spec: FramingSpec) -> dict:
    """round-trip / receive check with the reused decoder; verifies outer and (if specified) inner checks"""
    fr = decode_cc2500_fec_interleaved(coded, pn9_bit_reversed=spec.pn9_bit_reversed,
                                       sync_prefix=spec.address if spec.outer_covers_address else b"",
                                       crc_poly=spec.outer.poly, crc_init=spec.outer.init,
                                       crc_xorout=spec.outer.xorout, g0=spec.conv_g0, g1=spec.conv_g1)
    if fr is None:
        return {"ok": False}
    pt = bytes(fr.plaintext)
    inner_ok = None
    if spec.inner is not None:
        i = spec.inner
        c = i.crc(pt[i.cover_from:i.cover_to])
        inner_ok = (pt[i.hi_pos] << 8 | pt[i.lo_pos]) == c
    return {"ok": fr.crc_ok and inner_ok is not False, "plaintext": pt, "outer_ok": fr.crc_ok, "inner_ok": inner_ok,
            "viterbi_errors": fr.viterbi_errors}


# ---------------------------------------------------------------- generic field packing
@dataclass(frozen=True)
class Field:
    """one plaintext byte position: a constant, an identity byte, a control channel or a reserved (check) slot"""
    pos: int
    kind: str                     # "const" | "id" | "control" | "check"
    value: int = 0                # const value / id byte index / neutral control value
    name: str = ""


def pack(fields: Sequence[Field], length: int, ids: Sequence[int] = (), controls: Optional[dict] = None) -> bytes:
    out = bytearray(length)
    controls = controls or {}
    for f in fields:
        if f.kind == "const":
            out[f.pos] = f.value & 0xFF
        elif f.kind == "id":
            out[f.pos] = ids[f.value] & 0xFF
        elif f.kind == "control":
            out[f.pos] = int(controls.get(f.name, f.value)) & 0xFF
    return bytes(out)
