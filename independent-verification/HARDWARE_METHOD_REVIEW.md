# Review of the R2 / USBCTL1 / TFIX1 hardware procedures

**Procedure reviewed:** `hopdiag-usb-audit/FIRST_HARDWARE_TEST.md` at `ac04210`.

## What the 25-second first test can and cannot establish

| Claim | Established by the 25 s test? | Why |
|---|---|---|
| Framing, identity and capabilities on real USB CDC | Yes | |
| Lifecycle on real hardware: ARM, APPLY, restart, STOP, link watchdog, lease | Yes, one sample each | Restart observed through IDENT records |
| Real `protocol_init()` path used by APPLY | Yes | EPOCH and IDENT records after APPLY |
| IV-F001 (unrequested restart on APPLY+STOP) | **No** | The tool never sends APPLY and STOP in one USB write |
| Worst-case service time | **No** | Light logging, no bind-phase concurrency, a handful of STATUS replies |
| Scheduler effects (lateness, race frequency) | **No** | 25 s; operational packets are not logged |
| TFIX1 effect | **No** | Different image; see E-5 |
| Host or serial-transport defects versus firmware defects | Partly | The capture file records every byte with host timestamps. Firmware-side counters (LOG_COUNTS) can be compared with host counts |

## Distinguishing failure sources (what each record lets the operator separate)

| Source | Discriminating record |
|---|---|
| Host software | Report JSON vs capture file: every `Z` line is present in the capture with a valid checksum |
| Serial transport | Bad-checksum lines in the capture; LOG_COUNTS `usb_bytes`, `dropped` and `partial` vs bytes received |
| Capture quality (RF instrument) | Only relevant to E-5; instrument `rpd`, sync and length statistics |
| Radio configuration | STATUS `tx=`, `opt=`, IDENT record identity vs the preset table |
| Setup error (wrong image) | `fw=p51r2c1` in replies, pre-flash SHA-256, and absence of `p51r2c1` in TFIX1 |
| USB-control overhead | `service_max_us`, `late*`: USBCTL1 vs R2 under the same load |
| Timer correction | Gap count, R2 vs TFIX1 (E-5) |

## Efficient validation sequence (two flashes, aircraft off, minimal transmitter changes)

1. **Flash USBCTL1** (flash 1). Model page once: RX 00, Option 2.
2. E-3 first test (existing, 25 s), then **E-3b**: the new F001 check (APPLY+STOP in one write; expect no extra IDENT). This needs a host-tool addition; see DEVELOPER_ACTIONS D-4.
3. E-4 stress, 10 min: logging on, STATUS every 50 ms, plus a bind-phase segment. The bind phase needs one Bind press, which is the only extra transmitter action.
4. E-2 idle baseline, 10 min, USBCTL1, no commands.
5. **Flash TFIX1** (flash 2). E-5 RF gap count with the receive-only instrument.
6. **Flash R2** (recovery) for the E-5 comparison run. Strictly that is a third flash, but it is also the recovery step the procedure already requires.

The order puts the R2 comparison last so that it doubles as recovery.

## Quantitative criteria

- **E-3:** all steps pass; 0 bad lines; IDENT 090013 within 1 s of APPLY; revert IDENT 080014 within 2.5 s of watchdog expiry.
- **E-4:** see TIMING_BUDGET.md §6.
- **E-5:** see EXPERIMENT_RECOMMENDATIONS.md.
