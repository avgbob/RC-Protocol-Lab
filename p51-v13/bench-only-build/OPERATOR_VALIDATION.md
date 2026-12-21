# Operator-side validation plan for cfa0382

**Status:** procedure only. No flashing, radio transmission or aircraft test has been performed. The image is an unvalidated bench build. Keep the original module firmware available for restoration. The first trial uses no aircraft.

## What this binary actually reports

| Requested quantity | Existing observation | Interpretation |
|---|---|---|
| Maximum `p51_service()` duration | None | No entry/exit timing surrounds the function. The 500 µs target is unverified. |
| RF callback lateness | None | The scheduler checks a timer difference and can print debug text, but emits no numeric late-callback event. Packet timestamp spacing is only a proxy. |
| Missed RF callback deadlines | None | No counter or diagnostic event. A long inter-packet interval is a symptom, not a definitive missed-deadline count. |
| Queue high-water mark | None | `LOG_METRICS.b` is instantaneous queued-record depth when emitted, not a maximum. It can be deferred while the queue is busy. |
| Dropped diagnostic records | `LOG_OVERFLOW.a` | Direct internal drop count **when the overflow event is emitted**. A sequence gap or USB corruption is additional evidence of incomplete capture. The overflow event can be deferred indefinitely at sustained full load. |
| USB throughput | Recorder `usb.raw` byte count divided by capture time | Host-received average, not device-side CDC acceptance rate. `usb.raw` retains exact received bytes. |
| USB partial writes or endpoint stalls | None | `usb_cdcacm_tx` return value is used but not recorded. Queue growth and lower host throughput are indirect and do not isolate the cause. |
| Maximum event enqueue cost | `LOG_METRICS.a` or `LOG_OVERFLOW.b` | Direct `p51_record()` call duration, **not** service/format/USB time. |

Source: `buildsrc/Multiprotocol/SGF22_nrf24l01.ino:59–139` and `Multiprotocol.ino:743–817`. The source commit and exact binary hash are in `BENCH_PROVENANCE.json`. RX07 and RX08 enter operational mode without A0/A1; `FLIGHT_START` is a transmitter state event, not evidence of aircraft binding.

## Logic analyzer reach

A 24 MHz, eight-channel analyzer can timestamp accessible digital signals. If the module's radio CE and SPI CSN pins are available **without altering the board**, probing CE, CSN, SCK and ground may show radio transaction cadence and unusually late or missing SPI activity. It cannot identify the exact start and finish of `p51_service()`, record queue depth, count lost diagnostic records, or reveal the software's scheduled callback deadline. USB full-speed signaling is 12 Mbit/s; 24 MHz sampling is not a reliable USB protocol or firmware-execution trace. Do not attach analyzer channels to USB D+/D− for a timing verdict. A logic analyzer alone cannot verify the 500 µs service bound with this binary. An instrumented GPIO pulse or on-target timing counter would require a later firmware change and build.

## Downloads and integrity

* Bench binary: https://raw.githubusercontent.com/avgbob/RC-Protocol-Lab/cfa0382b63ac01e12d64a075a05106d9483becbf/p51-v13/bench-only-build/P51_BENCH_ONLY_UNVALIDATED_AETR.bin
* Compatible read-only recorder: https://raw.githubusercontent.com/avgbob/RC-Protocol-Lab/codex/p51-configurable-diagnostic-audit/p51-v13/bench-only-build/bench_recorder.py
* Complete branch archive, including recorder dependencies: https://github.com/avgbob/RC-Protocol-Lab/archive/refs/heads/codex/p51-configurable-diagnostic-audit.zip

The recorder was added after cfa0382. It imports `contributor-kit/diagnostic.py` and bundled serial support from the full repository archive. It opens COM4 for reading and sends no serial commands. Do not use the original `launcher.py` for this binary: its integrity check expects the earlier `a625…077d` image.

On Windows PowerShell, after extracting the complete repository archive and locating its `p51-v13` directory:

```powershell
Set-Location .\p51-v13
Get-FileHash .\bench-only-build\P51_BENCH_ONLY_UNVALIDATED_AETR.bin -Algorithm SHA256
py -3 .\bench-only-build\bench_recorder.py --help
```

The expected SHA-256 is `7298e090a06c41d558d794a89c7d62c8c59335a1ef7671b48a88bb7579118d99`; the file is 61,556 bytes and ends with `multi-x00001b81-01030477`. If the hash differs, stop.

## Proposed operator sequence, pending approval

1. Save the known-working IRX4 Plus image and radio model settings. Remove the aircraft from the bench. Keep the P51 and F35 powered off. Do not connect the optional CC2652P on COM7; it is unnecessary for the first trial.
2. After the operator chooses to flash the bench-only image manually, use the Taranis Q X7 EdgeTX **External RF = MULTI, protocol SGF22, subtype F35, channel order AETR, receiver number 07, option 0**. Keep Internal RF off, throttle low and switches neutral. RX07 is operational-only and does not initiate a bind sequence. The external module **will transmit RF** when enabled, even without an aircraft.
3. Confirm Windows Device Manager shows the module at COM4. Start the read-only recorder before enabling External RF or cycling the module:

   ```powershell
   py -3 .\bench-only-build\bench_recorder.py --port COM4 --seconds 60 --rx 7 --option 0 --out .\bench-only-build\capture-rx07-log-on
   ```

4. Repeat once with **the same RX07 setting and option 1** (logging intentionally disabled), using a new output directory. Use a 60-second recording. Do not interpret the empty USB log as a failed RF test.

   ```powershell
   py -3 .\bench-only-build\bench_recorder.py --port COM4 --seconds 60 --rx 7 --option 1 --out .\bench-only-build\capture-rx07-log-off
   ```

5. Optional analyzer measurement, only if CE/CSN are safely accessible: common ground, analyzer input to CE and CSN, 24 MHz sample rate, 5-second acquisition in the middle of each 60-second run. Do not probe a signal with unknown voltage or interrupt module power. Record rising CE or the first TX SPI transaction per cycle and compare option 0 versus option 1. This measures an **external activity proxy**, not `p51_service()` time.
6. Only after the transmitter-only observations are reviewed, consider a separate F35 receiver trial with motors disconnected. Use the known-working F35 and a separately documented identity/bind setting. Do not infer aircraft control from USB replies. Avoid any P51 test in this initial timing review.

## Expected results and decision rules

| Check | Expected | Stop or fail condition |
|---|---|---|
| Hash and image layout | Exact hash, 61,556 bytes, expected trailer | Any mismatch. |
| RX07 option 0 USB record | `IDENT` for `090013`, `RECONNECT`, `FLIGHT_START`, then periodic `LOG_METRICS` when the queue is idle. No A0/A1 events. | USB corruption, unexpected bind activity, or no diagnostic records after COM4 and module state are checked. `FLIGHT_START` alone does not prove RF success. |
| RX07 option 1 USB record | No event records by design. | Any diagnostic event suggests option misconfiguration. |
| Capture integrity | No `LOG_OVERFLOW`, sequence gaps, invalid lines, trailing fragment or USB error. | Any loss or corruption makes a timing/throughput comparison inconclusive. A quiet no-reply run cannot stress worst-case logger production. |
| 24 MHz activity proxy | Nominal operational period 3,970 µs; compare option 0/1 median and tail spacing over a five-second sample. | Missing bursts or systematic extra gaps trigger investigation. There is no defensible hard jitter pass threshold yet because analyzer edge-to-callback offset and target service time have not been measured. |
| Service-time safety | **Not testable with this image and listed analyzer alone.** | Do not certify the 500 µs bound or contributor readiness from these trials. |

The transmitter-only RX07 run has no expected receiver replies, so it cannot generate the sustained 251.89 reply events/s worst case. It verifies basic USB and RF activity only. The remaining hardware gate is a measured maximum `p51_service()` duration and callback lateness under sustained reply traffic, USB backpressure and disconnect, with a direct on-target timing instrument in a later reviewed image.
