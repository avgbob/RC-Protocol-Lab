# Operator validation: consolidated bench image

**Image:** `P51_BENCH_CONSOLIDATED_UNVALIDATED_AETR.bin`. The SHA-256 is in `EXPECTED_SHA256.txt`.

**Status:** bench-only, unvalidated. One flash. No flight testing.

**Safety.** For every aircraft step:
- propeller removed (or motors disconnected);
- throttle minimum;
- aircraft restrained on the bench;
- servo actuation kept to a minimum.

Keep the known-good module firmware available for restoration.

## 0. Get the files (PowerShell)

After the branch `claude/p51-diagnostic-corrective-implementation` is pushed (see `CODEX_FINAL_HANDOFF.md`), download it as a zip from GitHub and extract it. Or use the delivered `P51_Consolidated_Implementation.zip`. Then:

```powershell
Set-Location .\p51-v13\consolidated-build
(Get-FileHash .\P51_BENCH_CONSOLIDATED_UNVALIDATED_AETR.bin -Algorithm SHA256).Hash.ToLower()
Get-Content .\EXPECTED_SHA256.txt
(Get-Item .\P51_BENCH_CONSOLIDATED_UNVALIDATED_AETR.bin).Length
py -3 .\bench_recorder.py --help
```

**Stop if:**
- the two hashes differ;
- the size is not the one in `EXPECTED_SHA256.txt`.

Flash the module with your usual method.

**Recorder rules:**
- It is read-only and sends nothing.
- Every capture needs a **new** `--out` directory.
- After `--seconds` it keeps reading for up to `--drain-seconds` until the capture tail is verified.

**Analyse any capture with:**

```powershell
py -3 .\analyze_capture.py .\captures\<name>
```

**Q X7 setup for every step:**
- External RF = MULTI, protocol SGF22, subtype F35, channel order AETR.
- Internal RF off.

**A0/A1 in this procedure** are the bind and confirmation packets, not step names.

## Stage A: transmitter-only screening (aircraft off; about 20 minutes)

| Step | Action | Command | Pass |
|---|---|---|---|
| A-1 | Confirm the Q X7 model page shows an **Option** field for SGF22. Set RX 07, option 0. External RF **off**. Start the recorder, then turn External RF on within 10 s. | `py -3 .\bench_recorder.py --port COM4 --rx 7 --seconds 30 --out .\captures\A1-rx07` | See **A-1** below. |
| A-2 | External RF on for at least 20 s **before** starting the recorder (late connection). | `py -3 .\bench_recorder.py --port COM4 --rx 7 --seconds 20 --out .\captures\A2-late` | `identity_hex` 090013 present. `precapture.backlog_delivered` ≥ 4. `integrity` not `corrupt_or_overflow`. Previous image: identity missing and 19 drops. |
| A-3 | Set option 1 first, then start the recorder. | `py -3 .\bench_recorder.py --port COM4 --rx 7 --option 1 --seconds 20 --out .\captures\A3-opt1` | 0 bytes received. `integrity` = `logging_disabled`. |
| A-4 | Option 0, recorder on. Switch the option to **1 at about 15 s** and back to **0 at about 35 s**. | `py -3 .\bench_recorder.py --port COM4 --rx 7 --seconds 60 --out .\captures\A4-live` | No records between the switches. After re-enable: `SESSION` (raw ends `01`), `OFF_TIMING`, `OFF_COUNTS` with b ≈ 15,000 (callbacks: about 3 per 3.97 ms slot × 20 s), then `LOG_METRICS` with c=0. `logging_off_windows` has one entry. `data_loss` false. |
| A-5 | Recorder on (120 s). Step through RX 00…09, pausing about 8 s on each. **Do not press Bind.** | `py -3 .\bench_recorder.py --port COM4 --rx 9 --seconds 120 --out .\captures\A5-presets` | `events.jsonl` has one `EPOCH` per change with b = RX number, then the IDENT values in **A-5** below. No `A0_SEND`. |
| A-6 | RX 08, External RF off→on with the recorder running. | `py -3 .\bench_recorder.py --port COM4 --rx 8 --seconds 20 --out .\captures\A6-rx08` | IDENT 080014/8F, RECONNECT, FLIGHT_START; no bind events. |

**A-1 pass:**
- SESSION, then EPOCH (b=7).
- IDENT a=589,843 (0x090013), b=241 (0xF1).
- RECONNECT, FLIGHT_START.
- LOG_METRICS, LOG_TIMING and LOG_COUNTS about once a second.
- `integrity` = `complete_capture`, `tail_verified` true, no A0/A1 events.

**A-5 pass, IDENT values:**

| Preset | IDENT a (identity) | IDENT b (CRC) |
|---|---|---|
| RX00, RX08, RX09 | 0x080014 | 0x8F |
| RX01–04, RX07 | 0x090013 | 0xF1 |
| RX05–06 | 0x41000F | 0x72 |

`events.jsonl` shows identities as decimal: 0x080014 = 524,308; 0x090013 = 589,843; 0x41000F = 4,259,855.

## Stage B: timing and backpressure

**B-1. Logging on versus off, transmitter only.**
- Setup: RX 07, aircraft off.
- Switch the option at about 40 s (to 1) and at about 80 s (back to 0).
- Command: `py -3 .\bench_recorder.py --port COM4 --rx 7 --seconds 120 --out .\captures\B1-onoff`
- Read `timing` (logging on) and `logging_off_windows[0]` (logging off).

**B-2. Backpressure without an aircraft (real records, no synthetic traffic).**
- Setup: RX 03, aircraft off, press **Bind** on the Q X7 and keep bind active for the whole capture. The A0 loop produces about 190 records/s (about 6 kB/s).
- Command: `py -3 .\bench_recorder.py --port COM4 --rx 3 --seconds 60 --pause 15:200 --pause 35:1000 --out .\captures\B2-pause`
- Analyse: `py -3 .\analyze_capture.py .\captures\B2-pause --min-bytes 1500`

What to expect:
- The 200 ms pause should lose nothing.
- The 1,000 ms pause must show **accounted** loss: LOG_COUNTS b increases plus sequence gaps, and `data_loss` true. That is expected here.
- The burst after each pause gives the U-1 drain rate.

**B-3. Disconnect and reconnect.**
- Run `py -3 .\bench_recorder.py --port COM4 --rx 7 --seconds 20 --out .\captures\B3-a` and stop it with Ctrl+C at about 10 s.
- Then run `... --seconds 20 --out .\captures\B3-b`.
- In B3-b: the first `SESSION` reports what was pending; any stale bytes appear only in `stale_lines_before_session` / `earlier_session_records`; `invalid_lines` is empty.

**B-4. Full-rate workload with the local F35.** This is optional but is the only full-rate test available without the P-51.
- It rebinds the F35 to a diagnostic identity. Rebind it to its usual transmitter afterwards.
- Setup: F35 on the bench with props off, powered.
- Bind: RX 01, start the recorder, press Bind, power the F35 when the instructions say so.
- Command: `py -3 .\bench_recorder.py --port COM4 --rx 1 --seconds 600 --out .\captures\B4-f35-rx01`

Expect:
- ACK_EMPTY.
- 14 A1_SEND and 14 A1_TX_LATCHED with b=1.
- FLIGHT_START.
- OP_REPLY about 250/s.
- `a1_tx_completion.class` = `completed`.

This also tests the passive A1 observation on hardware.

**Without B-4:** full-rate sustained logging (U-2) stays unverified until the contributor's P-51 run. Idle LOG_METRICS traffic is not full-rate logging.

### Acceptance criteria

| ID | Measured from | Criterion |
|---|---|---|
| L-1 | `timing.service_max_us` (B-1 on, B-2, B-4) | ≤ 500 µs |
| L-2 | same, worst over all captures | ≤ 1,300 µs. Above 1,300 µs: stop, because a single call can then reach the 1,500 µs deadline margin. |
| L-3 | `LOG_METRICS` a (enqueue µs) | ≤ 20 µs. Previous image measured 2 µs idle. |
| R-1 | `timing.late_max_us` (on) vs `logging_off_windows[0].late_max_us` (off), RX07 | on ≤ off + 5 µs |
| R-2 | `timing.late100` and off `late100` | 0 for RX07. Bind captures: bind polls are 50–65 µs late by design and count in late25 only. |
| U-1 | `backlog_bursts[].bytes_per_s` (B-2, B-4) | ≥ 25,000 B/s. Derivation in `P51_CONSOLIDATED_DESIGN.md` §8. |
| U-2 | B-4: `in_capture_loss` all 0, `data_loss` false over 600 s | required before contributor full-rate captures |
| C-1 | every capture | `invalid_lines` empty, apart from counted stale lines straight after a reconnect. Every loss appears under one of: precapture, earlier experiment, in-capture, suppressed. |
| C-2 | every option-0 capture that ended normally | `tail_verified` true (`ended_by` = `tail_verified`) |
| F-1 | B-4 | 14/14 A1_TX_LATCHED b=1 (transmitter-side completion only) |

## Stage C: logic analyzer (optional)

Use it only if the nRF SPI pins or test pads are reachable without disassembly or soldering. Otherwise skip Stage C: nothing in Stage D depends on it.

**Questions it answers:**
- (1) Does the A1-phase SPI write sequence match V13 slot for slot (F-1 fidelity)?
- (2) Does logging shift the payload-write time (R-3)?

**Connections:**

| Signal | Channel |
|---|---|
| GND | common ground |
| CSN | CH0 |
| SCK | CH1 |
| MOSI | CH2 |
| MISO | CH3 |

CE is not available: it is held active on the board, and its source macros are empty.

**Settings:**
- 24 MHz sample rate (about 5 samples per bit at the 4.5 MHz SPI clock).
- SPI decoder: mode 0, MSB first, CS active low.
- Trigger: CSN falling. Capture length 1 s.

**Reference transcript.** Run on a PC with Python and g++:

```
python3 host-harness/expected_spi_transcript.py --rx 1 --slots a1
```

This prints the expected per-A1-slot SPI writes from the actual source.

Run Stage C during B-4 (an A1 phase needs a real ACK; there is no forced ACK in this image).

## Stage D: P-51 contributor experiments (only after Stage A passes and L-1/L-2/R-1/R-2/U-1 pass)

**Preconditions:**
- Contributor safety setup.
- Stock P-51 transmitter available.
- One recorder capture per step, with a new `--out` for each.
- For reconnect steps: start the recorder, *then* turn on External RF or re-select the RX number, *then* power the aircraft.

**D-1. RX 08: stock identity, reconnect only, no Bind.**
1. Confirm the stock transmitter still controls the P-51.
2. Switch the stock transmitter off.
3. Power-cycle the aircraft.

- **Replies > 0:** the stored stock identity accepts V13 operational packets (row 3, order 0). This is not a fresh bind. Go to D-2.
- **0 replies:** stop and return the capture. This is an operational-compatibility finding (H3/H2). Do not bind.

**D-2. RX 00: stock identity, V13-style bind with passive A1 observation.**
- **No ACK_EMPTY:** acquisition problem. Stop.
- **ACK, 14/14 latched, replies and surfaces respond:** V13 binding works at the stock identity. Go to D-3.
- **ACK, 14/14 latched, no replies:** go to D-2b.
- **Not all latched:** transmitter-side problem. Stop.

**D-2b (conditional). RX 09: inter-A1 power-down contrast.**
- If it binds where RX00 did not, inter-A1 radio state matters (H6). Stop and report.
- If it fails too, go to D-5.

**D-3. RX 01: novel identity, same hop row.**
- **Replies and surfaces respond:** go to D-4.
- **ACK but no replies:** go to D-5.

**D-4. Persistence.** Power-cycle the aircraft, then run each step as reconnect only:
1. RX 07. Expected: replies.
2. Power-cycle, then RX 08. Expected: none if the new identity replaced the stock one.
3. Restore the stock pairing with the stock transmitter.

Stop: the questions (accepts a new identity, persists) are answered.

**D-5 (conditional, ordered; stop at the first success).**
1. RX 03: listening shows whether the aircraft echoes 50/51 for the identity.
2. RX 04: stock-like hand-over. It changes **both** the two extra A0 and the grid alignment, so it is not a timing-only test.
3. RX 02: 28 vs 14 A1.

**RX 05/06** (generated identity on another row) run only if RX01 succeeds and a different-row question remains.

Each step costs one aircraft power cycle. **Normal path:** D-1, D-2, D-3, D-4, five power cycles. **Worst case:** about nine.
