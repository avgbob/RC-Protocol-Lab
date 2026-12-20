# Re-analysis of P051-20261220-053251 (offline, from the stored recordings)

Captures: 162 (155 raw captures); hashes all verify; transcript timing used.
Link identity 550800b1fd; operational class: 9-byte payloads (operational class = payload length with the most distinct payloads (engine.operational_class)).
Frame classes of the identity: {'0': {'frames': 1801, 'distinct': 1}, '1': {'frames': 2166, 'distinct': 9}, '9': {'frames': 518, 'distinct': 228}}

## Per-channel inventory (link phases, 1 Mbit/s)

| ch | captures | s | raw | op frames | op/s | short | short/s | other classes | other ids | op gaps (ms: n) |
|---|---|---|---|---|---|---|---|---|---|---|
| 57 | 56 | 328.6 | 4546 | 336 | 1.02 | 3967 | 12.07 |  | 0 | 95: 10, 32: 7, 414: 7, 4: 7, 286: 6, 64: 6 |
| 28 | 26 | 157.2 | 798 | 152 | 0.97 | 0 | 0.0 |  | 8 | 159: 5, 255: 5, 4: 5, 127: 5, 68: 4, 28: 4 |
| 26 | 3 | 5.0 | 31 | 13 | 2.6 | 0 | 0.0 |  | 0 | 95: 2, 64: 2, 68: 1, 32: 1, 318: 1, 187: 1 |
| 46 | 3 | 5.0 | 10 | 4 | 0.8 | 0 | 0.0 |  | 0 | 223: 1, 656: 1, 513: 1 |
| 64 | 1 | 2.0 | 10 | 4 | 2.0 | 0 | 0.0 |  | 0 | 728: 1, 223: 1, 382: 1 |
| 49 | 2 | 6.0 | 18 | 3 | 0.5 | 0 | 0.0 |  | 0 | 95: 1, 1241: 1 |
| 73 | 1 | 2.0 | 32 | 3 | 1.5 | 0 | 0.0 |  | 0 | 386: 1, 191: 1 |
| 68 | 1 | 2.0 | 2 | 2 | 1.0 | 0 | 0.0 |  | 0 | 1532: 1 |
| 50 | 1 | 2.0 | 6 | 1 | 0.5 | 0 | 0.0 |  | 0 |  |
| 7 | 1 | 2.0 | 1 | 0 | 0.0 | 0 | 0.0 |  | 0 |  |
| 41 | 1 | 2.0 | 8 | 0 | 0.0 | 0 | 0.0 |  | 0 |  |
| 47 | 1 | 2.0 | 0 | 0 | 0.0 | 0 | 0.0 |  | 0 |  |
| 51 | 1 | 2.0 | 0 | 0 | 0.0 | 0 | 0.0 |  | 0 |  |
| 65 | 1 | 2.0 | 4 | 0 | 0.0 | 0 | 0.0 |  | 0 |  |
| 66 | 1 | 2.0 | 0 | 0 | 0.0 | 0 | 0.0 |  | 0 |  |
| 67 | 1 | 2.0 | 3 | 0 | 0.0 | 0 | 0.0 |  | 0 |  |
| 69 | 1 | 2.0 | 1 | 0 | 0.0 | 0 | 0.0 |  | 0 |  |
| 70 | 1 | 2.0 | 0 | 0 | 0.0 | 0 | 0.0 |  | 0 |  |
| 71 | 1 | 2.0 | 1 | 0 | 0.0 | 0 | 0.0 |  | 0 |  |
| 72 | 1 | 2.0 | 0 | 0 | 0.0 | 0 | 0.0 |  | 0 |  |
| 79 | 1 | 2.0 | 17 | 0 | 0.0 | 0 | 0.0 |  | 0 |  |
| 82 | 1 | 2.0 | 1 | 0 | 0.0 | 0 | 0.0 |  | 0 |  |
| 83 | 2 | 6.0 | 0 | 0 | 0.0 | 0 | 0.0 |  | 0 |  |

Channels never captured in the link phases: [0, 1, 2, 3, 4, 5, 6, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 27, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 42, 43, 44, 45, 48, 52, 53, 54, 55, 56, 58, 59, 60, 61, 62, 63, 74, 75, 76, 77, 78, 80, 81, 84]

## Control positions (operational frames; held = 1.5 s or more after NOW)

| position | captures | held | transition / before NOW | held byte values differing from rest 940180807f14001042 |
|---|---|---|---|---|
| aileron_left | A120,A126,A128 | 17 | 6 | b0: {'b9': 3, '80': 2, '91': 2, 'b8': 2, 'a1': 1}; b4: {'01': 15, '7f': 2} |
| aileron_right | A130,A132,A134 | 7 | 14 | b0: {'b8': 2, 'a5': 1, '9c': 1, '81': 1, 'b4': 1}; b3: {'80': 2, '88': 1, '89': 1, '91': 1, 'ca': 1}; b4: {'ff': 5, '01': 2} |
| elevator_left | A092,A094,A100 | 2 | 12 | b0: {'85': 1, 'a1': 1}; b3: {'80': 1, 'ff': 1}; b5: {'18': 2} |
| elevator_right | A102,A104,A106 | 11 | 16 | b0: {'b9': 2, '99': 1, '84': 1, 'b4': 1, 'a9': 1}; b2: {'80': 10, '81': 1}; b3: {'ff': 6, '01': 5}; b4: {'7f': 6, 'b8': 2, '3f': 1, 'd2': 1, 'ce': 1}; b5: {'18': 11} |
| rudder_left | A108,A110,A112 | 11 | 3 | b0: {'84': 2, 'b5': 1, '8c': 1, '95': 1, '9c': 1}; b1: {'01': 5, '09': 2, '10': 1, '18': 1, '25': 1}; b2: {'ff': 6, '01': 4, '3d': 1}; b5: {'18': 11} |
| rudder_right | A114,A116,A118 | 13 | 16 | b0: {'80': 2, '94': 2, 'a4': 2, '95': 1, '98': 1}; b1: {'01': 5, '0d': 3, '32': 1, '28': 1, '24': 1}; b2: {'ff': 5, '80': 3, '7c': 2, '7d': 1, '0a': 1}; b5: {'18': 11, '14': 2} |
| switch3_p1 | A136,A138 | 9 | 6 | b0: {'b5': 1, 'b9': 1, '89': 1, '9c': 1, '85': 1}; b5: {'14': 4, '10': 3, '18': 2} |
| switch3_p2 | A140,A142,A144 | 5 | 9 | b0: {'b4': 2, '95': 1, 'b8': 1, '89': 1}; b2: {'80': 4, '81': 1} |
| switch3_p3 | A146 | 1 | 0 | b0: {'81': 1}; b2: {'81': 1} |
| throttle_full | A086,A088,A090 | 0 | 11 |  |
| throttle_half | A080,A082,A084 | 13 | 19 | b0: {'95': 2, '80': 2, 'a1': 2, 'b1': 1, '94': 1}; b1: {'9d': 3, '4c': 2, '84': 2, '25': 1, '32': 1}; b5: {'18': 13} |

## Field assignment (held frames against the rest value)

- aileron: byte 4 [MEASURED], rest 7f, {'left': '01 (88% of 17)', 'right': 'ff (71% of 7)'}
- elevator: byte 3 [INFERRED], rest 80, {'right': 'ff (55% of 11)'}
- rudder: byte 2 [INFERRED], rest 80, {'left': 'ff (55% of 11)'}

Bytes not attributed (held value differs from rest under 3 controls or more: changed over the session): {'5': ['elevator', 'rudder', 'throttle']}

## Settings of the raw captures

- link_ x30: (continued: no stop, no retune)
- link_ x18: chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75
- retry x12: chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75
- ready x7: chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75
- retry x7: chip nrf24 / preset nrf1m / ch 28 / sync 710f55 / rxraw 32 75
- ready x4: chip nrf24 / preset nrf1m / ch 28 / sync 710f55 / rxraw 32 75
- link_ x3: chip nrf24 / preset nrf1m / ch 26 / sync 710f55 / rxraw 32 75
- link_ x3: chip nrf24 / preset nrf1m / ch 46 / sync 710f55 / rxraw 32 75
- link_ x3: chip nrf24 / preset nrf1m / ch 28 / sync 710f55 / rxraw 32 75
- tx_on x2: chip nrf24 / preset nrf1m / ch 39 / sync 710f55 / rxraw 32 85
- tx_on x2: chip nrf24 / preset nrf1m / ch 78 / sync 710f55 / rxraw 32 85
- tx_on x2: chip nrf24 / preset nrf1m / ch 61 / sync 710f55 / rxraw 32 85

Integrity totals: {'usbdrop_bytes': 0, 'firmware_discards': 61, 'fifo_overflows': 0}

## Comparison: S03-20261220-021920 (identity 550800b1fd, operational class 9)

| ch | s | op frames | op/s | short/s | op gaps |
|---|---|---|---|---|---|
| 12 | 2.0 | 105 | 52.5 | 0.0 | 4: 50, 28: 40, 60: 9, 32: 4 |
| 27 | 2.0 | 38 | 19.0 | 17.0 | 32: 5, 36: 5, 60: 5, 4: 5 |
| 73 | 70.0 | 16 | 0.23 | 0.0 | 704: 1, 1078: 1, 4: 1, 1333: 1 |
| 28 | 20.0 | 1 | 0.05 | 0.0 |  |
| 46 | 2.0 | 1 | 0.5 | 0.0 |  |
| 57 | 2.0 | 1 | 0.5 | 0.0 |  |
| 61 | 2.0 | 1 | 0.5 | 0.0 |  |
| 10 | 2.0 | 0 | 0.0 | 0.0 |  |

- link_ x17: chip nrf24 / preset nrf1m / ch 73 / sync 710f55 / rxraw 32 75
- tx_on x12: 
- link_ x2: chip nrf24 / preset nrf1m / ch 48 / sync 710f55 / rxraw 32 75
- tx_on x1: chip cc2500 / phy 500000 250000 / ch 28 / sync aaaa / rxraw 32 75 / chip cc2500 / phy 500000 250000 / ch 28 / sync 5555 
- tx_on x1: chip cc2500 / preset nrf250k / ch 28 / sync aaaa / rxraw 32 75 / chip cc2500 / preset nrf250k / ch 28 / sync 5555 / rxra
- tx_on x1: chip cc2500 / phy 125000 62500 / ch 28 / sync aaaa / rxraw 32 75 / chip cc2500 / phy 125000 62500 / ch 28 / sync 5555 / 
