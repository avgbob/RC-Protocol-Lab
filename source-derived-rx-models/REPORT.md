# Source-Derived Receiver Architecture Modeling for SAYZON F35 / SGF22

## Pinned Source Commits

- **silver13/BoldClash-BWHOOP-B-03**: master @ b07bc63f3cffbc8d68cac4e55459531eadd06b42
  - Key files: `Silverware/src/rx_bayang_protocol.c`, `rx_nrf24_bayang_telemetry.c`
- **BETAFPV/LiteSilverware**: master @ ea17cf7f0d57d3212c89208692b22708dbeeaae5
  - Nearly identical telemetry state machine
- **stanekTM/RX_Bayang_Servo**: main @ 4f1afd1846926e34cd43a829b7bd74fa6dcb64f3
  - Simpler packet-driven hop after acceptance

## Source State-Machine Summary

### Silverware non-telemetry (`rx_bayang_protocol.c`)
- On FIFO not empty: **nextchannel() before** payload read/decode.
- Valid packet updates `lastrxtime`, clears skip/timingfail.
- Timeout: if no rx > HOPPING_NUMBER * PACKET_PERIOD + 1000 µs, reset to last good channel then hop; set timingfail.
- Time-based skip: if elapsed periods ≥ skip+1, hop and increment skip (up to HOPPING_NUMBER+1).
- PACKET_PERIOD ≈ 3300 µs (stock TX override 3000 µs).

### Silverware telemetry (`rx_nrf24_bayang_telemetry.c`)
- On valid decode: if telemetry, start `beacon_sequence()` (TX then hop after TX complete via status check).
- Else hop immediately after accept.
- Same timeout and skip logic, but skip disabled while `telemetry_send`.
- Advances **after** telemetry transmission.

### RX_Bayang_Servo
- Hop **after** successful 0xA5 data packet processing.
- No explicit timeout/skip; relies on loop timing and failsafe counter.

**Conclusion on hop timing**: Silverware advances channel **before** processing for non-telem, **after** telemetry send for telem variants. Repeated packets on same channel are possible only if hop is delayed by telem.

## Offline Models Implemented

See `rx_models.py`:
1. PacketDrivenHopAfter (Servo-style)
2. PacketDrivenHopOnDetect (Silver non-telem)
3. PacketDrivenWithTimeout (Silver telem + recovery)
4. TimeDrivenAdaptive
5. FixedChannelParked
6. AdaptiveScan

Parameters use F35 SLOT_US=3970; no arbitrary F35 mechanisms added.

## Model Comparison Matrix (predicted, 1s baseline, no loss)

| Model                  | TX1_asc pps | TX2_desc pps | V11_inter pps | V12_asc pps | Notes |
|------------------------|-------------|--------------|---------------|-------------|-------|
| PktAfter               | 253        | 84          | 127          | 253        | Direction sensitive |
| PktOnDetect            | 253        | 84          | 127          | 253        | Same as above |
| Pkt+Timeout            | 253        | 126         | 126          | 253        | Better on desc |
| TimeDrivenAdaptive     | 253        | 50          | 65           | 253        | Poor mismatch |
| FixedParked            | 64         | 63          | 64           | 64         | Single-ch natural |
| AdaptiveScan           | 253        | 0           | 127          | 253        | Locks poorly on desc |

Full JSON: `model_comparison.json`

## Predicted vs Observed (from prior F35 corpus)

- **Single-channel telemetry concentration**: Naturally explained by FixedParked or telem-delay models that stay on last channel for reply. Packet-driven hop-on-detect does not concentrate unless TX is fixed or loss forces park.
- **Anchor migration**: Can emerge from timeout recovery (reset to last good then hop) or AdaptiveScan reacquisition. Observed migrations (e.g. TAG1 68→36) consistent with loss-triggered recovery rather than pure time-driven.
- **Mismatched traversal (desc vs asc)**: Usable control possible (pps >60) for Pkt+Timeout and Fixed; lower for pure time-driven. Matches prior observation that descending TX remains controllable.
- **Phase stability**: High for matched ascending; lower for interleaved. Predicted gaps ~4–16 ms match observed ~31.76 ms cycle multiples under partial observation.
- **59.7 ms median intervals**: Consistent with missed visits under 8-slot cycle (2×31.76 or 3× etc.) when RX parks or recovers slowly; not requiring alternative schedule.

## Explicitly Rejected / Surviving Hypotheses

**Rejected**:
- Pure time-driven hopping without packet trigger: poor mismatch tolerance, contradicts usable control on reverse traversal.
- Simultaneous multi-channel acceptance as normal mode: source shows single RF_CH at a time; multi-ch replies in aggregates are likely reporting-interval artifacts or transient recovery.
- Channel advance always after telem: non-telem Silverware advances on detect.

**Surviving**:
- Packet-driven hop with timeout-based recovery (Silverware core): explains hop, recovery after miss, telem delay allowing concentration.
- Fixed-channel parked reception during loss or specific modes: explains strong single-channel telemetry and some C28 anomalies if scanner lag or post-bind park.
- Hybrid: adaptive scan for initial reacquisition + packet-driven thereafter.

## Minimal Future Experiments to Distinguish

1. Controlled single-channel TX with known loss bursts: measure recovery hop count and telem channel stability. Distinguishes timeout-reset vs pure park.
2. Interleaved vs reverse traversal with high-rate logging of accepted channel: phase slip vs lock failure.
3. Telemetry timing relative to control packet: measure if RX stays on channel for reply (telem model) or hops immediately.
4. Exact 8-slot vs 4-slot dwell observation under fixed TX: residual histograms to confirm cycle family.

## Reproducibility

- Script: `rx_models.py` (SHA not computed; deterministic)
- Input: F35 SLOT_US=3970, HOP_CHANNELS=4, TIMEOUT_MULT=4
- No production changes; V11/V12, PR #1231 untouched.
- Source pinned above.

Negative results: current models cannot uniquely distinguish all C28 flight-address traffic from scanner FIFO lag without slot-level original dumps of channel-select commands. Evidence supports both genuine off-row and attribution error under transition latency.
