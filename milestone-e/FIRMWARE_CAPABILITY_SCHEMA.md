# Firmware and instrument capability schema `rc-lab-capabilities/1` (Milestone E)

The host builds this document from what the connected firmware **says**: the `HELLO` / `CAPS` / `VERBS` replies and the `fw=` identity. It never comes from a device name. The GUI shows what is present. Absent optional capabilities are not errors (`SINGLE_INSTRUMENT_ARCHITECTURE.md`).

```json
{
  "format": "rc-lab-capabilities/1",
  "source": "firmware",
  "instrument": {"role": "primary", "port": "COM4", "transport": "usb-cdc", "fw": "p51r2e3",
                 "firmware_sha256": "<from the host's image registry, or null if unknown>",
                 "classification": "development, hardware-unvalidated"},
  "control": {"protocol": 1, "presets": "0-9", "lease_max_s": 120, "link_ms": 2000,
              "commit_point": "restart", "revision": "c4r3+e2"},
  "candidates": {"supported": true, "schema": 1,
                 "fields": ["id", "a0", "crc", "row", "ord", "hop", "a1", "grid", "lis", "cold", "rc"],
                 "readback": "CFG", "digest": "fnv1a32-effective-v1"},
  "observation": {"own_tx_log": true, "independent_rx": false},
  "supplementary": []
}
```

**How each field is obtained:**
- **`candidates.supported`:** `CAPS` contains `cv=1` **and** `VERBS` contains `CFG`. Otherwise the instrument offers the reference presets only.
- **`firmware_sha256`:** the host cannot read the image hash over USB. It is filled from the image registry (`BENCH_PROVENANCE.json`) only when the operator confirms which image was flashed. Otherwise it is `null`, and evidence records `fw` only.
- **`observation.independent_rx`:** `false` for a single module. Its own log is internal instrumentation.
- **`supplementary`:** lists any further instrument that is *actually connected and identified*, with its own capabilities. An empty list is the normal, complete state.

**Fallbacks:**

| Firmware | `candidates.supported` | GUI |
|---|---|---|
| `p51r2e3` | true | arbitrary candidates (final build, submitted for review) |
| `p51r2e2` | true | arbitrary candidates (development build) |
| `p51r2e1` | — | refused by the host library (built on the rejected c4 r2) |
| `p51r2c4r3`, `p51r2c4`, `p51r2c3x`, `p51r2c2` | false | reference presets only, through `SET preset` |
| `p51r2c1` | — | refused (superseded) |
| anything else | — | refused by the host library: unknown identity |
