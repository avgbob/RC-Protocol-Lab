# Hardware calibration: what is missing and the smallest session that supplies it

## The claim that no calibration exists: confirmed

- All 712 `.lines` files, plus acquisition texts and transcripts, were searched. Six sessions identify their instrument; **none has more than one**.
- `sonoff_f35_stock_bind_ch28_20261218` is metadata only; its capture file was never committed.
- So the inter-receiver timestamp error, relative drift and differential latency are all unmeasured. The 100 µs and 200 ppm values are assumptions, and the candidate labels them that way correctly.

## Four different things

| Level | State |
|---|---|
| Software correctness | Tested here: FAIL |
| Synthetic ground-truth accuracy | Tested here: FAIL |
| Empirical timing calibration | Not done |
| Two-receiver hardware acceptance | Not done |

## Corrections to the candidate's plan

- **Five repetitions are too few.** Both receivers must catch both boundary frames. Of the four real boundary recordings, only two had adjacent boundary frames.

| Assumption | Chance one bind is usable | Binds for 95% chance of ≥ 1 usable | Binds for 95% chance of ≥ 6 usable |
|---|---|---|---|
| 10% loss | 66% | 3 | 13 |
| 29% loss (P51-R2) | 25% | 11 | 39 |

- **Residuals do not measure a constant latency difference.** They show scatter only; a fixed delay in one receiver is absorbed into the offset (IA-16). The result is an *effective* offset for that receiver pair and firmware.
- **Bounds must not be certified on the data that set them.** Split the usable binds.
- **It will not enable automatic retune** (IA-04).

## Minimum session

**Needs:** two IRX4 receivers running the same receive-only `hdrx` firmware. Confirm that two are available; every committed session used one. No flashing by the lab during the session, and no lab transmission: the operator binds their own transmitter and aircraft as usual, propellers removed.

1. Put both receivers close to the transmitter, on **channel 28, no retune**, on one host with a microsecond monotonic clock (three past sessions ticked at about 15.6 ms).
2. **One-minute loss check.** With the transmitter in bind, move the receivers until each loses less than 10%. This cuts the number of binds from about 39 to 13.
3. Record continuously. Repeat the bind until **6 are usable** (last A0 and first A1 on adjacent slots, on both receivers). Swap the USB ports after the third. Stop at 20 binds and report if 6 were not reached.
4. Leave one bind recording for at least 60 s of flight frames, for drift.
5. Keep raw lines, both transcripts, hashes, loss counters and the host clock source.

## Analysis, fixed in advance

| Quantity | Method | Pass condition |
|---|---|---|
| Transmission identity | Slot shift from the A0→A1 boundary, checked against the ACK and 0x51 replies heard by both | Same shift from both, in all 6 |
| Timestamp scatter | Pair residuals from binds 1–3 set the bound | Binds 4–6 stay inside it |
| Relative drift | Segment intervals over ≥ 60 s | Inside the declared bound, in both halves |
| Constant latency difference | Not identifiable from this session | Record as unknown. Only a shared electrical reference, such as a logic analyzer on both modules, could measure it; whether suitable test points are reachable is unverified |
