# PAN2025 and XN297 reply timing

**Result.** The stock flight recordings favor a gap near 328 µs. Of three candidate values, only **647.5 µs** has a verified manufacturer example here. **327.5 µs** fits the observations and is expressible in XN297L timing fields. **303.5 µs** is also expressible but the claimed PAN2025 source remains unverified. A numerical fit cannot identify the fitted chip, software or registers.

## Manufacturer evidence and time origins

* [PAN2025B product specification v1.4](https://wiki.panchip.com/download/1582/), §§1–1.1, documents a 32-bit MCU with integrated radio, ACK communication and 1 Mbps or 250 kbps. Its [product page](https://wiki.panchip.com/ble-lite/2-4g-soc-sip_32bit-mcu/pan2025_series/) and specification did not supply a verified PAN2025 ACK timing register definition or reference implementation. The vendor media search for PAN2025 returned the specification and a download tool. None of the three values can be assigned a PAN2025 time origin from those sources.
* [XN297L datasheet v5.2](https://wiki.panchip.com/download/871/), ordering table, lists XN297LBW as the marking for XN297LBSB, SOP8. See §5.4 steps 4–5 for RX_DR and automatic ACK, §5.6 Fig 5-2 for the two radios' timelines, §6.4 for framing, the SPI command table for least-significant byte first and W_ACK_PAYLOAD, and BB_CAL register 0x1F on pp. 33–34. The captures provide no aircraft BB_CAL readback or verified aircraft firmware. A compatible frame format does not identify an XN297LBW.
* [Panchip XN297L application FAQ v1.4](https://wiki.panchip.com/download/1836/), §3.11 pp. 10–11, explicitly calculates **647.5 µs** from point ④ to ⑤ for 1 Mbps, eight bytes. Point ④ is valid reception completed and automatic turn to TX at the responder. Point ⑤ is start of ACK packet transmission. RX_DR is associated with packet acceptance. Neither MCU interrupt entry nor the sender's TX_DS interrupt defines this interval. The radio may already emit a carrier before the first preamble bit.
* [SDK 1.0.6](https://wiki.panchip.com/download/875/), `01_SDK/2M_1M/3_LINE_SPI/enchanced_mode/src/rx/rf.c` (vendor spelling), lines 343, 368, 378 and 389 supply the bytes, write BB_CAL, enable auto ACK and conditionally enable payloads. [SDK 1.0.5](https://wiki.panchip.com/wp-content/uploads/dlm_uploads/2022/03/XN297L_SDK_V1.0.5.zip) and 1.0.6 both yielded only two distinct matching single-line BB_CAL C/header initializers. Neither yields 303.5 or 327.5. See [hashes and scan](vendor-check.txt). This scan cannot exclude other distributions or dynamically assembled settings.

## Independent reconstruction

Field values are unsigned. Fig 5-2 and FAQ §3.11 give 10 µs RX exit plus 30 µs TX entry, followed by these intervals.

| BB_CAL field | Bits | Interval in µs |
|---|---|---|
| EX_PA_TIME | 20–16 | TX PLL enable to PA enable, 16 × field |
| TX_SETUP_TIME | 15–11 | PA enable to PLL open, 16 × field |
| TRX_TIME | 23–21 | carrier to packet, 8 × field + 7.5 |

At 1 Mbps one bit takes 1 µs. The enhanced scrambled frame occupies 24 preamble + 40 address + 10 control + 8N payload + 16 CRC bits. Therefore request lengths are 154 µs (eight-byte bind) and 162 µs (nine-byte flight). ACK lengths are 90/98 µs (empty/status). ACK duration affects the listening window, not the ACK start. Neglecting bench propagation and demodulator offset, request start to ACK start equals request airtime plus responder gap.

| Evidence | BB_CAL bytes in SPI order | EX_PA, setup, TRX fields | Gap after RX completion | ACK start from bind / flight start |
|---|---|---|---:|---:|
| Arithmetic example only | 12 45 47 9C 46 | 7, 8, 2 | 303.5 | 457.5 / 465.5 |
| Arithmetic example only | 12 4D 67 9C 46 | 7, 9, 3 | 327.5 | 481.5 / 489.5 |
| FAQ and SDK | 12 ED 67 9C 46 | 7, 29, 3 | 647.5 | 801.5 / 809.5 |

All numbers in the last two columns are µs. The first two rows use the **same modeled ④–⑤ definition**. No independent source establishes that convention for the reported 303.5. The 24 µs difference equals one preamble at this rate. Counting a second preamble to reconcile them would double count framing. The field triples are nonunique (62, 66 and 110 combinations before operational constraints).

**Compatibility check.** Let A be the three programmable intervals excluding the fixed 40. The sender's RX_SETUP_TIME bits 10–6 give R = 16 × field and RX_ACK_TIME bits 5–0 give W = 32 × field at 1 Mbps. Fig 5-2 requires A > R + 20 and A + ACK airtime < R + W − 80. With the SDK sender settings R = 320 and W = 576, both short examples fail the first condition. All pass the second. These are timing-field illustrations, not verified two-radio configurations. The stock sender's settings are unknown.

## Recordings and uncertainty

[Capture provenance and decoder](README.md) and [computed results](reconciliation.txt). Use adjacent CRC-valid same-address/channel 9→0/1-byte frames in one file with positive start spacing below 1,500 µs, including the entire long prediction. The recorder polls the nRF and subtracts a fixed 32-byte capture duration. That constant cancels in a difference. Polling jitter, FIFO delay, clock scale, attribution and systematic offsets remain. Empirical percentiles describe sample dispersion, not confidence bounds on radio edges.

| Session | Pairs | Start spacing p05 / median / p95 µs | Median minus 489.5 µs |
|---|---:|---:|---:|
| F35 P051 | 16 | 477 / 491.5 / 497 | +2 |
| F35 P052 | 209 | 481 / 492 / 497 | +2.5 |
| P51 R1 | 27 | 482 / 493 / 495 | +3.5 |
| P51 R2 | 1,532 | 481 / 489 / 497 | −0.5 |

Within a descriptive ±10 µs, the three flight predictions match 2, 1,736 and 0 of 1,784 observations respectively. Each session median favors 327.5 even though R2 dominates by count. File-balanced median start spacings are 491.75, 492, 493 and 489 µs. Excluding queued records and files reporting USB loss preserves session medians. The single directly paired P51 R2 A048 bind observation (480 µs) is 1.5 µs below the 481.5 prediction. A consistent offset of roughly 24–28 µs would be needed to align the shorter prediction. No calibrated clock or interrupt trace bounds that systematic error.

## Does a late write predict a status reply?

The FAQ says a missed deadline can yield an automatic empty reply. It does not guarantee subsequent delivery. Test a one-payload model. With no pending payload, a write succeeds before the deadline with probability f. After an empty reply, a late write survives until the next service with probability l. A status consumes the payload. Thus P(S|S) = f and P(S|E) = l + (1−l)f. Both SS and EE are possible. These are effective probabilities, not measured SPI latencies. The same equations describe a firmware state machine.

Predict the second reply conditional on observing both slots. Rotate one of three retained runs per channel out for testing, fit on the other eight runs with add-one smoothing, compare against a first-reply-independent status probability. Lower mean log loss in bits per second reply is better.

| Test | Independent | Delayed |
|---|---:|---:|
| Held-out runs 0 / 1 / 2 | 0.813 / 1.376 / 0.795 | 0.479 / 0.526 / 0.440 |
| Separate F35 R3 normal pairs (1,304) | 1.195 | 0.472 |
| Stock F35 P052 (43) | 0.884 | 0.646 |
| Stock P51 R2 (40) | 1.389 | 1.107 |

Transfer rows freeze the fit on 475 retained pairs (f = 0.114, l = 0.919). Stock pairs use consecutive observed replies 3.8–4.15 ms apart on the same channel/file. **Failure of transfer** is clearest in P51. Given 24 first statuses, the model expects 2.75 SS and observes 13. Across retained cycles a separately refitted predictor using both previous replies beats one using just the last in every fold. This suggests additional phase information. Missing replies, selected complete pairs and clustered runs limit generalization. A late write is plausible but insufficient as a unique explanation.

## Controlled negative evidence

In the archived F35 3.4.1 R2 log, 12 runs suppress six of eight scheduled transmissions while retaining one channel pair. The S flag suppresses actual transmission while advancing the schedule. After removing the first ten cycles of each run, 91, 145, 147 and 143 of 159 cycles still show a reply on channels 24, 39, 55 and 71 respectively. This excludes a requirement for recent successful traversal of the other three channels. Across 22,840 complete full-schedule comparisons, reply PID advanced one modulo four over six intervening transmissions. Zero and four hidden increments remain indistinguishable. See [PID analysis](README.md#4-what-the-reply-packet-id-measures). Replies cannot certify cross-channel reception. No equivalent controlled P51 run or independent RF-power measurement is established.

## Replay

From this directory with the pinned Git objects described in README.md, use Python 3.12, Bash and standard utilities. The vendor downloads are only needed for the source check.

```bash
set -eo pipefail
python3 -B reconcile.py | diff -u reconciliation.txt -
python3 -B pid.py | diff -u pid.txt -
d=$(mktemp -d)
for id in 871 1836 875 1582; do
  curl -fsSL "https://wiki.panchip.com/download/$id/" -o "$d/$id"
done
curl -fsSL https://wiki.panchip.com/wp-content/uploads/dlm_uploads/2022/03/XN297L_SDK_V1.0.5.zip -o "$d/105"
python3 sources.py "$d" --extended | diff -u vendor-check.txt -
```
