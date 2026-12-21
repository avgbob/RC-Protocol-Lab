# Affected protocols

Sharing `loop()` is not a failure. A protocol is listed only for a concrete return value at upstream `bcf063c`. "Failure demonstrated" means a hardware or executable observation of the bad interval for that protocol, not the existence of the scheduler.

## USA-A (missed compare)

Exposure is: some callback returns a period within about one 0.5 µs tick of the time already used before the `CCR1` store, often enough that the match lands on the clear. That is a property of the built binary and of interrupt load, not of the protocol name.

| Case | Platform | Exposure | Failure demonstrated |
|---|---|---|---|
| Any STM32, AVR or XMEGA build of current HEAD | all three | The sequence is compiled in | No stock-protocol capture in this audit |
| F-35 calibration at P = 20 µs (our hook, not upstream) | STM32 | Return matched the poll's own runtime | Yes as a timing signature in the Dec 14 log: excess 32,772 µs, one revolution. Documented in the calibration notes. Not re-flashed here. The hooks made it reachable; the sequence is upstream |
| HOPDIAG 3.3 USB | STM32 | In-callback host work moves the end of a short slot | Signature only. Four tours, see `HISTORICAL_HARDWARE_EVIDENCE.md`. Not a register capture. Not a stock protocol |
| R2 P51 diagnostic | STM32 | Same sequence; USB work is outside the callback | Not re-litigated. The ELF has the stock order. This audit does not repeat the 152-event claim as a new measurement |

No upstream protocol is marked broken by USA-A.

## USA-B (overrun of a period ≥ 16.384 ms)

Late detection is off for these returns. The failure still needs an overrun. None of these overruns was demonstrated.

| Protocol | Return (µs) | Scheduled ticks | Platform | Overrun demonstrated |
|---|---:|---:|---|---|
| FrSky RX | 18000 | 36000 | all | no |
| MLink | 18136, 22720, 28712 | 36272, 45440, 57424 | all | no |
| SLT | 19000 | 38000 | all | no |
| LOLI | 20000 | 40000 | all | no |
| ASSAN | 22520 | 45040 | all | no |
| Height | 22700 | 45400 | all | no |
| Corona | 26791 | 53582 | all | no |
| Hubsan | 28000 | 56000 | all | no |
| ESky150 v2 | 30000 | 60000 | all | no |
| J6 Pro | 30000 | 60000 | all | no |

DSM RX at 15000 µs and V761 at 15730 µs stay under the threshold. Their late detection is on.

## USA-C (the shift does not survive 32768 µs)

`next_callback` is a `uint16_t`. The return is promoted, shifted, and truncated. `scheduler_host` checks the conversions.

| Protocol | Source return | Ticks actually added | Scheduled interval | When |
|---|---:|---:|---:|---|
| FrSky V bind | 53460 µs (`FrSkyV_cc2500.ino:148`) | 41384 | 20.692 ms | bind loop only; data path returns 9006 µs and is exact. Literal is Deviation `frsky1way` and was chunk-scheduled at ~53.46 ms until `9b499ab7` |
| IKEA Ansluta | 65535 µs (`IKEA_Ansluta_cc2500.ino:56`) | 65534 | 32.767 ms | every callback, one packet each. Added in PR 566 after the truncating scheduler. The comment asks for 65 ms |
| NanoRF | 40000 µs (`NanoRF_nrf24l01.ino`, `NANORF_PACKET_PERIOD`) | 14464 | 7.232 ms | every callback, one 7-byte payload, no second state. Added 2020-09-07, after the truncating scheduler. No MULTI release scheduled 40 ms |

No capture in this audit shows a FrSky V bind failing, or an Ansluta lamp failing, because of the truncated interval. The encoding defect is the wrong interval, not a measured link failure. A return of exactly 32768 µs would schedule 0 ticks. No callback returns that constant.
