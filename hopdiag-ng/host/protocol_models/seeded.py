"""Pinned MultiProtocol seed-to-channel rules; source behavior, not stock RF proof."""
from __future__ import annotations


def _step(state: int) -> int:
    return (state * 0x0019660D + 0x3C6EF35F) & 0xFFFFFFFF


def kn_wltoys(seed: int) -> list[int]:
    """KN_nrf24l01.ino kn_calculate_freqency_hopping_channels, WLTOYS."""
    state, channels = seed, []
    for _ in range(100000):
        if len(channels) == 4:
            return channels
        state = _step(state)
        channel = ((state >> 8) % 73) + 2
        if ((channel ^ seed) & 1) == 0 or channel in channels:
            continue
        channels.append(channel)
    raise ValueError('KN source rule did not converge')


def redpine(seed: int) -> list[int]:
    """Redpine_cc2500.ino REDPINE_init: 49 operational indexes and bind 0."""
    state, channels = seed, []
    for _ in range(100000):
        if len(channels) == 49:
            return channels
        state = _step(state)
        channel = ((state >> 8) % 255) + 1
        if any(abs(previous - channel) <= 1 for previous in channels):
            continue
        channels.append(channel)
    raise ValueError('Redpine source rule did not converge')


def dsmx(mfg_id: bytes) -> dict:
    """DSM.ino DSM_calc_dsmx_channel and DSM_set_sop_data_crc, DSMX only."""
    if len(mfg_id) != 4:
        raise ValueError('four CYRF manufacturer ID bytes required')
    sop_col = (mfg_id[0] + mfg_id[1] + mfg_id[2] + 2) & 7
    if sop_col == 0:
        raise ValueError('sop_zero_mutation_requires_rx_tx_addr0')
    state = (~int.from_bytes(mfg_id, 'big')) & 0xFFFFFFFF
    channels = []
    for _ in range(100000):
        if len(channels) == 23:
            seed = int.from_bytes(mfg_id[:2], 'big')
            return {'channels': channels, 'crc_seed_ch1': (~seed) & 0xFFFF,
                    'crc_seed_ch2': seed, 'sop_column': sop_col,
                    'pn_rows': [(ch - 2) % 5 for ch in channels],
                    'data_code_columns': [7 - sop_col, 8 - sop_col]}
        state = _step(state)
        channel = ((state >> 8) % 0x49) + 3
        if (channel ^ mfg_id[3]) & 1 or channel in channels:
            continue
        bands = [sum(3 <= ch <= 27 for ch in channels),
                 sum(28 <= ch <= 51 for ch in channels),
                 sum(52 <= ch <= 76 for ch in channels)]
        if (channel < 28 and bands[0] < 8 or
                28 <= channel < 52 and bands[1] < 7 or
                channel >= 52 and bands[2] < 8):
            channels.append(channel)
    raise ValueError('DSMX source rule did not converge')
