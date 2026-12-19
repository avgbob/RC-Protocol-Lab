# Shared behavioural specification for the capture validator (Python and JavaScript)

Behaviour id: **`hdng-capture-canon/1`**. It refines the observable behaviour of `hdng-capture-check/1`
(`host/hdcoll/capture_check.py` at `97f4a55`), so that two implementations given the same bytes, step, control and session
context return **byte-identical** `verdict`, `reason`, `instruction` codes and canonical facts.

Executable reading: `equivalence_vectors/canonical_reference.py` (stdlib, integer arithmetic). Public vectors:
`equivalence_vectors/vectors.json` (26 vectors). Status: emulator/simulated. This is a specification and test oracle,
not a production implementation.

Normative words: MUST / MUST NOT / SHOULD. Thresholds are the defaults in §13. Changing one changes the behaviour id.

## S1. Inputs and output

    check(bytes, step, control, context, caps, head_boundary) -> {verdict, reason, instruction, repeat, facts}

- `bytes`: the take exactly as received from the port, between the take's begin and end boundaries. Not a re-encoded
  string.
- `step` ∈ {`tx_alone, bind, link_rest, control, switches, rx_alone`} (`contrib_steps.json` ids, never page numbering).
- `context`: earlier outputs of the same session in order. Only those with verdict `valid` or `instrument-limited` are
  used.
- `caps`: declared capability descriptor (`fixed_channel`, pathway, firmware). Absent fields default to "unknown", and the
  rules then fall back to the format (§S10.2).
- `head_boundary` ∈ {`clean`, `unknown`}: `clean` only when the recorder knows the first byte begins a line.
- `verdict` is a pure function of `reason` (§S11). `repeat` = verdict ∈ {insufficient, contradictory}.

## S2. Decoding

1. Strip one leading UTF-8 BOM (`EF BB BF`).
2. Decode UTF-8, replacing every invalid sequence by U+FFFD. (Python `bytes.decode("utf-8", "replace")`; JS
   `TextDecoder("utf-8", {fatal: false})` on the whole take, or with `stream: true` per chunk.) How many U+FFFD appear
   does not matter: any line containing one is classified by §S4.1 alone.

## S3. Lines

1. **Reassembly.** The result MUST equal decoding the concatenation of all chunks. A chunk boundary inside CRLF, a
   multi-byte character or a token changes nothing (EQ-02, EQ-03).
2. **Terminators.** Replace CRLF by LF, then every remaining CR by LF, then split on LF. **No other character ends a line.**
   In particular U+000B, U+000C, U+001C-U+001E, U+0085, U+2028 and U+2029 do not (Python `str.splitlines()` MUST NOT be
   used; EQ-04, EQ-08).
3. **Partial head.** If `head_boundary` = `unknown` and line 1 is neither a full record (§S4) nor a known status line (§13
   prefixes), it is the partial head. It is excluded and flagged `partial_head`, and counted neither as malformed nor as
   other (EQ-06). A first line containing a record keyword that does not begin with `RX` or `@` is likewise the partial
   head.
4. **Partial tail.** If the text does not end with a terminator, the last segment is the partial tail. It is excluded and
   flagged `partial_tail`, and never counted as malformed (EQ-05). A CR at the very end counts as a terminator.
5. Each line is stripped of leading and trailing SPACE and TAB only (not Unicode white space). Empty lines are skipped,
   and they also break enhanced-format continuity (§S5.2).

## S4. Line classes and record grammars

1. **Forbidden characters.** A line containing any C0 control except TAB, DEL, U+FFFD, U+0085, U+2028 or U+2029 is
   **malformed** if it contains a record keyword (§13), else **other** (EQ-08).
2. **Grammars** use full-line matching. White space inside a grammar means `[ \t]` only, and hex means
   `[0-9A-Fa-f]{2}`. Payload hex is concatenated and lower-cased.

| kind | grammar (anchored) | fields |
|---|---|---|
| `auto` | `RX on channel:W*(\d+),W*Time:W*(\d+)usW*P:((?:W+HH)+)` | ch, printed interval, data |
| `enh` | `RX:W*(\d+)usW+C=(\d+)W+(?:Enhanced pid=(\d+)W+)?S=([YN])W+A=W*((?:HHW*)+)P\((\d+)\)=W*((?:HHW*)*)`, byte count = n | ch, printed, address, data |
| `enh_bad` | `RX:W*(\d+)usW+C=(\d+)W+Bad CRC` | counted as rejected, not a record |
| `det` | `(?:(250K|1M|2M)W+)?C=(\d+)W+(?:Enhanced pid=(\d+)W+)?S=([YN])W+A=((?:W*HH)+)W+P\((\d+)\)=((?:W*HH)+)`, byte count = n | ch, address, data; **no time** |
| `abs_raw` / `abs_rx` | `@(raw|rx) (\d+) (\d+) ((?:HH)+)((?: [^ \t]+)*)` | device clock t, ch, data |

3. A line that contains a record keyword but matches no grammar is **malformed**. This includes merged lines: two records
   joined by a lost LF never yield the second record (EQ-07). Byte-count mismatches are malformed.
4. **Evidence level:** if a take holds both `abs_raw` and `abs_rx`, only `abs_raw` records are used (same rule as the importer).
5. **Format:** `xn297dump-enhanced-text` if any `enh` record; else `xn297dump-text` if any `auto`/`det` record, or an
   `XN297 dump, address length=` header line; else `absolute-clock-lines` if any `abs_*` record; else none.
6. Statements (notes, titles, file names, `# operator` lines, `@note`) are never evidence. They change no fact (EQ-25).

## S5. Timing, epochs and loss

1. **Epochs.** An epoch starts at the take start and after every line beginning `# mpm-v2 bench ready`, `# hdng-rx ready` or
   `@restart`.
2. **Printed intervals.** `auto`: the printed value is an interval of the **main emitter** (§S7.2) only when the previous
   record is also the main emitter's, and only if it is > 0. `enh`: valid only when the previous line was an `enh` record with
   the same channel and address.
3. **Device clock.** Over consecutive main-emitter records within one epoch: `d = (t_i − t_{i−1}) mod 2^32`. Valid if
   0 < d ≤ 60,000,000 µs, else a **discontinuity** (EQ-10, EQ-11).
4. **Loss.** `usbdrop=` counts **bytes** (irx4_rx `hal_write`). With two or more `@ok … usbdrop=N` replies in the take,
   Δ = last − first (0 if negative). Lines lost = ⌈Δ / L⌉ + (number of `@serial` lines), where L is the longest
   `abs_*` record line in UTF-8 bytes plus 1 (minimum 1). `@dropped` lines (the page's own filter) are **not** loss (EQ-13).
5. **Timing basis:** `printed-interval` if any `auto`/`enh` record exists, `device-clock` if any `abs_*` record exists, else
   `none`. Host arrival times MUST NOT be used.
6. **Regularity.** Use the lower median m = s[(n−1) div 2] of the sorted intervals. "Near" means |d − m|·20 ≤ m. The timing
   is regular when near·10 ≥ 3·n. All arithmetic is integer arithmetic.

## S6. De-duplication

Only for device-clock records: a record whose (epoch, t, ch, data) equals one of the previous 8 kept device-clock
records is dropped and counted in `duplicates_removed`. Packets = records after de-duplication (EQ-12).

## S7. Emitters

1. **Identity key:** `("addr", address)` when the tool printed an address, else `("len", payload bytes)`. Identities of
   different kinds are never compared.
2. **Main emitter.** Session link identities L = identities of accepted `link_rest`/`control`/`switches` takes, plus the
   `bound_identity` of an accepted `bind`. If any present identity is in L, the main emitter is the present L-identity
   with the most records. Otherwise it is the present identity with the most records. Ties go to the earliest first
   occurrence. The session's own transmitter is never displaced by a more numerous neighbour (EQ-15).
3. **Channel attribution** (`link_rest` coverage). Candidate channels are channels with ≥ 3 main-emitter records. For a
   `len` identity with ≥ 3 candidates, a byte position is a **partition byte** when, on every candidate channel, its
   modal value covers ≥ 90 % of that channel's records (ties → lowest value), and the number of distinct per-channel
   modal values k satisfies 2 ≤ k < number of candidates. (k = number of candidates is a channel index, §S8.) If
   partition bytes exist, the anchor channel is the candidate with the most records (ties → lowest channel). Own
   channels are those whose partition-byte modal values equal the anchor's. The others are **secondary** and excluded
   from byte analysis (EQ-14). Documented limit: a legitimate field that takes 2 to k−1 values by hop slot is split
   falsely. The counterfactual policy (MATHEMATICAL_CONTINUATION S2) caps the cost at one repeat.

## S8. Byte roles

1. **Modal frames:** main-emitter records of the most common payload length (ties → earliest first occurrence),
   for `link_rest` excluding records on secondary channels (§S7.3).
2. **Excluded positions** (not controls). First match wins:
   1. the value changes on more than 1/2 of consecutive frames;
   2. run sequence R (consecutive equal values collapsed) has |R| ≥ 8, ≥ 6 distinct values, and one step
      (b − a) mod 256 covering ≥ 60 % of the run transitions;
   3. ≥ 3 channels, a distinct modal value per channel, each ≥ 90 % pure (channel index);
   4. **deterministic cycle:** |R| ≥ 8, every value in R has exactly one successor, the successors form a single cycle
      over all values of R, |R| − 1 ≥ 2 · (number of values), **and** the mean run is shorter than an operator's hold
      (frames < 5 · |R|). This catches phase, sequence and counter fields of any step size that change on at most half
      the frames (EQ-16). It spares genuine back-and-forth controls (EQ-17) and a switch flipped repeatedly with holds,
      which is also a 2-cycle but a slow one (EQ-26).
3. A value is **held** at a position when it occurs in ≥ 5 modal frames. A position **moved** when it holds ≥ 2 values and
   is not excluded.

## S9. Session rules

1. **Repeat.** Keys are (ch, data, printed interval or null, device time or null). A take with ≥ 30 records repeats an
   accepted take A when, for some alignment offset k with overlap ≥ 90 % of the new take, ≥ 90 % of the new keys equal
   A's at that offset. Shortened, cut and re-labelled copies are repeats (EQ-21).
2. **Foreign emitter.** For `link_rest`, `control`, `switches`: if the present and session identities share a kind and no
   present identity is in L → `CON_FOREIGN_EMITTER`.

## S10. Verdict precedence (first rule that fires)

1. Integrity, in order:
   1. no records, and the last status line that is either `Protocol selected: N` or an `XN297 dump, address length=` header (which counts as N = 63) has N ≠ 63 → `CON_WRONG_DEVICE_MODE` (EQ-19);
   2. no records and format none → `INS_NOT_A_CAPTURE`;
   3. malformed / (records before de-duplication + malformed) > 5 % → `INS_GARBLED`;
   4. lines lost / (records + lines lost) > 5 % → `INS_TRANSPORT_LOSS`;
   5. packets < 30 and step ≠ rx_alone → `INS_TOO_FEW_PACKETS`.
2. Session: repeat (§S9.1), then foreign emitter (§S9.2).
3. Step rules. Within a step, contradictory precedes instrument-limited, which precedes insufficient (EQ-20).
   - `tx_alone`: main ∈ L → `CON_TX_ALONE_LINK_PRESENT`; else VALID.
   - `bind`: regimes = identities in order of first run, with ≥ 5 records each. ≥ 2 regimes → VALID (`bound_identity` =
     the last). Else, if the first regime is a `tx_alone` identity → `INS_BIND_NEVER_BOUND`. Else `INS_BIND_STARTED_LATE`
     (EQ-23, EQ-24).
   - `link_rest`, in order:
     1. ≥ 2 moved positions → `CON_REST_MOVEMENT`;
     2. own channels < 3: fixed-channel tool (caps, or enhanced format, or one-channel device clock) →
        `LIM_FIXED_CHANNEL`; own + secondary ≥ 3 → `INS_CHANNELS_FROM_OTHER_EMITTER`; else `INS_TOO_FEW_CHANNELS`;
     3. discontinuities / (intervals + discontinuities) > 5 % → `INS_TRANSPORT_LOSS`;
     4. timing basis none → `LIM_TIMING_NOT_PROVIDED` (EQ-09);
     5. intervals < 10 → `INS_TOO_FEW_INTERVALS`;
     6. irregular → `LIM_IRREGULAR_SCAN_TIMING`;
     7. otherwise VALID.
   - `control` / `switches`: no moved position → `INS_NO_MOVEMENT` / `INS_NO_SWITCH_CHANGE`. Same moved set as an
     accepted control with a different name → `CON_SAME_BYTES_AS_OTHER_CONTROL`. Otherwise VALID.
   - `rx_alone`: ≥ 30 records of session identities → `CON_RX_ALONE_TX_ON`; else VALID (an empty take is valid, EQ-22).

## S11. Codes

| reason | verdict | instruction code | plain instruction (one, no RF terms) |
|---|---|---|---|
| VALID | valid | – | – |
| INS_NOT_A_CAPTURE | insufficient | I_RECORD_WITH_TOOL_RUNNING | Record the step again with the capture tool running. |
| CON_WRONG_DEVICE_MODE | contradictory | I_SELECT_XN297DUMP_AUTO | On the radio, select protocol XN297Dump, sub-protocol AUTO, then record this step again. |
| INS_GARBLED | insufficient | I_CLOSE_OTHER_PROGRAMS | Close other programs that use the device, then record this step again. |
| INS_TRANSPORT_LOSS | insufficient | I_KEEP_PAGE_IN_FRONT | Keep this page in front and the computer awake while recording, then record this step again. |
| INS_TOO_FEW_PACKETS | insufficient | I_CLOSER_FULL_TIME | Keep the transmitter about 1 m from the device, switched on, and record for the full time. |
| CON_REPEATED_RECORDING | contradictory | I_MAKE_NEW_RECORDING | This is the same recording as an earlier step. Make a new recording for this step. |
| CON_FOREIGN_EMITTER | contradictory | I_REMOVE_OTHER_DEVICES | Switch off other 2.4 GHz devices nearby, keep your transmitter about 1 m away, and record again. |
| INS_CHANNELS_FROM_OTHER_EMITTER | insufficient | I_REMOVE_OTHER_DEVICES | (same text) |
| CON_TX_ALONE_LINK_PRESENT | contradictory | I_AIRCRAFT_OFF | Switch the aircraft OFF, then record this step again with only the transmitter on. |
| INS_BIND_STARTED_LATE | insufficient | I_START_RECORDING_THEN_POWER | Switch the aircraft off, start recording first, and only then switch the aircraft on. |
| INS_BIND_NEVER_BOUND | insufficient | I_KEEP_RECORDING_UNTIL_BOUND | Start recording, then switch the aircraft on and keep recording until it is bound. |
| CON_REST_MOVEMENT | contradictory | I_HANDS_OFF_THROTTLE_LOW | Put the throttle at the bottom, do not touch any control, and record this step again. |
| LIM_FIXED_CHANNEL | instrument-limited | I_OPTIONAL_XN297DUMP_AUTO | Optional: choose XN297Dump sub-protocol AUTO and record once more. (Pathway A only; otherwise none.) |
| INS_TOO_FEW_CHANNELS | insufficient | I_FULL_TIME_HANDS_OFF | Record this step again for the full time, without touching the controls. |
| LIM_TIMING_NOT_PROVIDED | instrument-limited | – | – (no repeat: this tool mode prints no time) |
| INS_TOO_FEW_INTERVALS | insufficient | I_FULL_TIME | Record this step again for the full time. |
| LIM_IRREGULAR_SCAN_TIMING | instrument-limited | – | – |
| INS_NO_MOVEMENT | insufficient | I_MOVE_CONTROL_END_TO_END | Move the control to one end for 10 s, the middle for 10 s, the other end for 10 s. |
| INS_NO_SWITCH_CHANGE | insufficient | I_FLIP_EACH_SWITCH | Press or flip each switch once, 5 seconds apart, while recording. |
| CON_SAME_BYTES_AS_OTHER_CONTROL | contradictory | I_MOVE_ONLY_THIS_CONTROL | Move only this control and record this step again. |
| CON_RX_ALONE_TX_ON | contradictory | I_TX_OFF_AIRCRAFT_ON | Switch the transmitter OFF, leave the aircraft on, and record again. |

Instruction **texts** may be translated. The **codes** are what equivalence compares.

## S12. Conformance

1. An implementation conforms when, for every vector in `vectors.json`, run as its `rule` field says, it reproduces
   `expected.verdict`, `expected.reason`, `expected.instruction` and every field of `canonical` that it reports, under the
   same names.
2. **JavaScript notes:**
   - do not use `String.prototype.trim` (it strips U+000C, U+00A0 and other characters), `\s` or `split(/\r?\n/)`;
   - use `Number`/`BigInt`-safe integer arithmetic (device-clock values < 2^32 fit in a double);
   - compute modulo as `((b − a) % 2^32 + 2^32) % 2^32`;
   - use the counted-order tie-break of §S7.2. Insertion-ordered `Map` iteration reproduces "earliest first occurrence".
3. **Python notes:** do not use `str.splitlines()`, `re.search` on record grammars, `\s` or `statistics.median` (it averages the
   two middle values when n is even).
4. Python 97f4a55 conforms on 14 of 26 vectors (BROWSER_INTEGRATION_REVIEW §8). The differences are listed with their
   vector ids in `equivalence_vectors/results/python_97f4a55_equivalence.json`.

## 13. Defaults

min_packets 30; malformed, loss and discontinuity shares 5 %; min_channels_hop 3; min_frames_per_channel 3;
min_intervals 10; near-median 1/20; regular share 3/10; sustain 5; counter change share 1/2; regime frames 5; repeat
share 9/10; de-duplication window 8; max interval 60 s; partition purity 9/10; cycle traversals 2; XN297Dump protocol
number 63.

Record keywords: `RX on channel`; a line beginning `RX:`, `@raw` or `@rx `; `C=<n> [Enhanced pid=<n>] S=<Y|N>`.

Status prefixes (not a partial head): `XN297 dump, address length=`, `Detecting XN297`, `Trying RF channel`,
`Protocol selected:`, `Proto=`, `Multiprotocol version`, `Module Flash`, `EEPROM`, `Channel=`, `Packet detected`,
`Bad frame`, `No input signal`, `TEL_BUF_FULL`, `#`, `@`, `-----`.

Note on detection lines: real XN297Dump AUTO output contains detection lines with an `Enhanced pid=` field between `C=`
and `S=` (development recording "other-1"). The 97f4a55 `DET` pattern does not admit that field, so those lines are counted
as "other". §S4.2 admits it.
