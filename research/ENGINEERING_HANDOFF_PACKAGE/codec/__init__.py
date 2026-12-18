"""Standalone host-side reference codec for offline packet verification.

STRICT SCOPE NOTICE:
This package provides strictly offline host-side Python reference encoding,
decoding, CRC verification, and regression-testing utilities for passive RF
capture analysis. It contains ZERO transmitter firmware, ZERO radio-register
TX drivers, and ZERO flashing or active-transmission code.
"""

from .reference_codec import (
    SYNC_5B,
    PN9_BIT_REVERSED_30B,
    DecodedFrame,
    bit_reverse_byte,
    bit_reverse_bytes,
    cc2500_pn9_stream,
    pn9_whitening_table,
    crc16_ccitt,
    crc16_modbus,
    conv_encode_k3,
    viterbi_decode_k3,
    interleave_4x4,
    deinterleave_4x4,
    encode_frame_15b,
    encode_payload_13b,
    decode_coded_30b,
    align_cfcfcfcf_to_e7,
    align_e7_to_cfcfcfcf_29b,
    derive_op_id_bytewise_mod256,
    compute_rx_byte6_checksum,
    verify_rx_byte6_checksum,
    verify_inner_modbus_crc,
    verify_outer_ccitt_crc,
)

__all__ = [
    "SYNC_5B",
    "PN9_BIT_REVERSED_30B",
    "DecodedFrame",
    "bit_reverse_byte",
    "bit_reverse_bytes",
    "cc2500_pn9_stream",
    "pn9_whitening_table",
    "crc16_ccitt",
    "crc16_modbus",
    "conv_encode_k3",
    "viterbi_decode_k3",
    "interleave_4x4",
    "deinterleave_4x4",
    "encode_frame_15b",
    "encode_payload_13b",
    "decode_coded_30b",
    "align_cfcfcfcf_to_e7",
    "align_e7_to_cfcfcfcf_29b",
    "derive_op_id_bytewise_mod256",
    "compute_rx_byte6_checksum",
    "verify_rx_byte6_checksum",
    "verify_inner_modbus_crc",
    "verify_outer_ccitt_crc",
]
