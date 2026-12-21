# Candidate schema `rc-lab-candidate/1` (Milestone E)

A candidate is a JSON document. Validation, derivation and wire encoding are implemented in `milestone-e/backend/candidates.py`. Every field below maps one-to-one to a `SET` key of `RUNTIME_CONFIGURATION_CONTRACT.md`.

```json
{
  "format": "rc-lab-candidate/1",
  "candidate_id": "cand-090013-grid-listen-01",
  "label": "RX04 copy, A1 x 40",
  "protocol": "sgf22-f35",
  "aircraft_family": "P-51",
  "origin": {"kind": "duplicate", "of": "ref-RX04"},
  "immutable": false,
  "identity": {"id": "090013", "a0": "55"},
  "overrides": {"crc": null, "row": null, "order": null, "hops": null},
  "bind": {"a1_count": 40, "grid": true, "listen": true, "cold_a1": false, "reconnect": false},
  "notes": "free text; never sent to firmware"
}
```

| Field | Type | Rule | Class (inventory) |
|---|---|---|---|
| `identity.id` | 6 hex digits | required | operator input |
| `identity.a0` | 2 hex digits | default `55` | overridable (C for F-35) |
| `overrides.crc` | null or 2 hex digits | null = derived CRC-8/0x07 | derived / override |
| `overrides.row` | null or 0–4 | null = selector mod 5 | derived / override |
| `overrides.order` | null or 0–3 | null = selector & 3 | derived / override |
| `overrides.hops` | null or 4 distinct integers 0–83 | in traversal order; replaces row and order | override |
| `bind.a1_count` | 0–40 | 0 only with `reconnect` | overridable |
| `bind.grid`, `bind.listen`, `bind.cold_a1`, `bind.reconnect` | bool | `listen` and `cold_a1` are exclusive; `reconnect` excludes `grid`, `listen` and `cold_a1`, and needs `a1_count` = 0 | overridable |
| `aircraft_family` | `P-51` \| `F-35` \| `unknown` | **recorded, never used to change a rule** | — |
| `immutable` | bool | `true` only for the ten reference candidates | — |

**Derived view.** Computed by the independent reference `milestone-e/reference/sgf22_f35_reference.py` and returned by validation:

```json
{"selector": 28, "row": 3, "order": 0, "order_name": "table", "address": "550800148F",
 "hops": [21, 52, 36, 68], "overrides_in_effect": [], "expected_digest": "1A2B3C4D",
 "wire": ["SET id 080014", "SET a1 14", "SET grid 0", "SET lis 0", "SET cold 0", "SET rc 0"],
 "candidate_hash": "…"}
```

**Reference candidates.**
- `milestone-e/fixtures/reference_candidates.json` holds `ref-RX00` to `ref-RX09`, immutable, with their derived values.
- Duplicating one gives a mutable candidate whose `origin.of` names it.

**Validation errors.** Each has a stable `code`, the offending `field` and a sentence:

| Code | Meaning |
|---|---|
| `INVALID_NOID` | no identity |
| `PARAM_RANGE` | a value is out of range |
| `SYNTAX` | a value cannot be parsed |
| `INVALID_A1` | `a1_count` contradicts `reconnect` |
| `INVALID_COMBO` | flags that cannot be combined |
| `INVALID_HOPS` | duplicate hop channels, or one above 83 |

The same codes come back from the firmware's `VALIDATE`, so host and firmware validation can be compared.
