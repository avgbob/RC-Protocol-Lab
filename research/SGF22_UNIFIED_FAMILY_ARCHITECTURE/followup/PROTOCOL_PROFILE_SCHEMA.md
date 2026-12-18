# Protocol Profile Schema for Generalized HOPDIAG (`hd_profile_v1`)

**Purpose:** Define the exact, machine-validated JSON / C-struct schema describing a candidate RF protocol variant for passive-to-active characterization without recompiling the HOPDIAG firmware core.

---

## 1. JSON Schema (`hd_profile_v1`)

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "hd_profile_v1",
  "type": "object",
  "required": ["schema_version", "profile_id", "rf_phy", "addressing", "hopping", "framing", "timing", "capabilities"],
  "properties": {
    "schema_version": { "const": "hd_profile_v1" },
    "profile_id": { "type": "string", "pattern": "^[a-z0-9_-]{3,48}$" },
    "rf_phy": {
      "type": "object",
      "required": ["chip", "modulation", "bitrate_kbps", "xn297_scrambled", "xn297_crc16", "enhanced_mode"],
      "properties": {
        "chip": { "enum": ["NRF24L01", "XN297", "CC2500", "A7105", "CYRF6936"] },
        "modulation": { "enum": ["GFSK", "FSK", "DSSS"] },
        "bitrate_kbps": { "enum": [250, 1000, 2000] },
        "xn297_scrambled": { "type": "boolean" },
        "xn297_crc16": { "type": "boolean" },
        "enhanced_mode": { "type": "boolean" }
      }
    },
    "addressing": {
      "type": "object",
      "required": ["addr_len", "bind_addr_hex", "data_addr_rule"],
      "properties": {
        "addr_len": { "type": "integer", "minimum": 3, "maximum": 5 },
        "bind_addr_hex": { "type": "string", "pattern": "^[0-9A-Fa-f]{6,10}$" },
        "data_addr_rule": { "enum": ["tx_id_direct", "tx_id_with_fixed_tail", "bind_payload_echo", "fixed_shared"] },
        "fixed_tail_hex": { "type": "string", "pattern": "^[0-9A-Fa-f]{0,4}$" }
      }
    },
    "hopping": {
      "type": "object",
      "required": ["bind_channels", "num_hop_channels", "channel_source", "traversal_rule"],
      "properties": {
        "bind_channels": { "type": "array", "items": { "type": "integer", "minimum": 0, "maximum": 125 }, "minItems": 1, "maxItems": 8 },
        "num_hop_channels": { "type": "integer", "minimum": 1, "maximum": 16 },
        "channel_source": { "enum": ["explicit_list", "sgf22_lut_5x4_id0mod5", "sgf22_lut_5x4_id3mod5", "unknown_probe"] },
        "explicit_channels": { "type": "array", "items": { "type": "integer", "minimum": 0, "maximum": 125 } },
        "traversal_rule": { "enum": ["sequential", "sgf22_id23_mod4", "explicit_perm", "unknown_probe"] }
      }
    },
    "framing": {
      "type": "object",
      "required": ["payload_len", "checksum_type", "trea_offsets"],
      "properties": {
        "payload_len": { "type": "integer", "minimum": 4, "maximum": 32 },
        "checksum_type": { "enum": ["none", "sum8", "crc8_07", "crc8_8d", "crc8_b3", "unknown_probe"] },
        "trea_offsets": { "type": "array", "items": { "type": "integer", "minimum": 0, "maximum": 31 }, "minItems": 4, "maxItems": 4 }
      }
    },
    "timing": {
      "type": "object",
      "required": ["packet_period_us", "bind_period_us", "slot_cycle_len"],
      "properties": {
        "packet_period_us": { "type": "integer", "minimum": 1000, "maximum": 50000 },
        "bind_period_us": { "type": "integer", "minimum": 1000, "maximum": 50000 },
        "slot_cycle_len": { "type": "integer", "minimum": 1, "maximum": 256 }
      }
    },
    "capabilities": {
      "type": "object",
      "required": ["rx_ack_observable", "telem_payload_len", "requires_activation_step"],
      "properties": {
        "rx_ack_observable": { "type": "boolean" },
        "telem_payload_len": { "type": "integer", "minimum": 0, "maximum": 16 },
        "requires_activation_step": { "type": "boolean" }
      }
    }
  }
}
```

---

## 2. Firmware Compact C Struct Mapping (`sizeof(hd_profile_t) == 48 B`)

- On STM32, the host serializes only the validated binary/KV subset into a fixed 48-byte `hd_profile_t` struct in RAM (0 dynamic allocation, strict bounds checks returning `E_BAD_CFG` before touching the radio).
- Unknown fields marked `unknown_probe` automatically restrict the firmware to **passive sniff** or **zero-throttle diagnostic probe** modes until resolved.
