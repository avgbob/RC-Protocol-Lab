# C1 physical session S03-20261220-021920: frozen regression reference and re-analysis

Setup:
- IRX4 Plus with hdng-rx 0.3.1-candidate (installed from the radio); app 0.4.x; receive-only.
- SAYZON F35 stock transmitter and aircraft (motor disconnected).

The 96 recordings, the session record, the operator log and the original result are kept byte-exact in
`tests/fixtures/c1_hw_20261219/S03-20261220-021920/`, checked against the session index hashes. The original
session folder on the operator's PC is untouched. Regression: `host/tests/test_c1_hw_s03.py`.

## 1. What each capture contains

Every 32-byte capture after the XN297 preamble is counted in five separate ways:
- **raw** receptions;
- frames that **close the XN297 check**;
- frames of the **link identity** (5-byte address);
- receptions **above the nRF24 RPD level** (about -64 dBm);
- **distinct payloads** and **payload lengths**.

| Capture | Step | Ch | Raw | Identity frames | Above RPD | Distinct / lengths |
|---|---|---|---|---|---|---|
| A047 | transmitter alone | 28 | 15 | 13 (`c7953cbba5`) | 15 | 1 / 8 bytes |
| A055 | transmitter alone | 28 | 9 | 9 (`c7953cbba5`) | 9 | 1 / 8 |
| A056 | bind (20 s) | 28 | 184 | 172 (`c7953cbba5`) + 1 (`550800b1fd`) | 174 | 3 / 8 |
| A059 | link, first candidate | 73 | 45 | 6 (`550800b1fd`) | **0** | 6 / 9 |
| A061 | membership | 73 | 29 | 1 | **0** | 1 / 9 |
| **A062** | membership | **12** | 111 | **105** | 111 | 30 / 9 |
| **A063** | membership | **27** | 76 | **72** | 76 | 25 / 9 (38), 1 (22), 0 (12) |
| A082–A095 | 14 control steps | 73 | 0–54 | 0 (one step: 9) | **0** | — |
| A096 | timing (8 s) | 73 | 0 | 0 | 0 | — |

## 2. Why channel 73 was chosen

In the link step, the XN297 stage tried the energy candidates of the bound link in survey order: 48, 73, 12, 27.
- On ch 48 nothing closed the check.
- On ch 73, no frame carried the transmitter-alone address, but 6 frames carried a new address. The old rule ("the
  first channel where >= 3 frames of another address close the check") accepted the address change and stopped there.

So ch 73 became the link channel without comparing channels. Every control step and the timing capture followed it.

The receptions on ch 73 were almost all **below the RPD level and did not close the check**. They are noise, another
emitter, or the link received off its channel. This is the off-channel reception the result did not distinguish.
The membership survey run afterwards had the evidence: ch 12 carried 105 identity frames and ch 27 carried 72 in 2 s.
But nothing re-selected the channel.

**Corrected** (0.4.4):
- the guided steps and timing use the channel with the most link-identity frames in the membership survey;
- `extra_stages.xn297_capture_quality` judges a capture on identity frames: **useful** (>= 10), **weak**,
  **off_channel** (raw receptions, almost none of the identity, below RPD) or **empty**.

Re-judged S03:
- ch 12 is chosen;
- the ch 73 membership capture is "weak";
- 13 of the 14 control captures are "off_channel" or "empty".

The fields and timing could not be established from this session's control captures. Re-analysis cannot change
that: the data is not there. A new run is needed, and with 0.4.4 it captures on ch 12.

What the membership captures do allow, without new hardware:
- ch 12 alone has 30 distinct link payloads in 2 s;
- frame interval classes of about 4,000 µs, with revisits about 28–32 ms apart on one channel (the link hops);
- the 9-byte link payloads vary in byte 0, the other bytes are constant at rest
  (`b80180807f10001042`, `b90180807f10001042`, …);
- on ch 27 there are also 0- and 1-byte frames (`e0`) of the same identity, which closed the XN297 check.

The short frames look like replies sent from the aircraft side. That is a hypothesis to test, not a finding.

## 3. Start-up capture A056 and the nine A1 frames

A056 spans 15.9 s of transmitter-identity frames on ch 28 (172 frames), in this order:
1. `a0090b81000800b1`: the transmitter-alone frame, 162 times;
2. at +15.63 s, nine frames `a1000000000800b1`;
3. at +15.85 s, one empty frame;
4. at +19.31 s, the first frame of the new identity: `550800b1fd`, payload `8d0180807f10001042`.

The A1 frames are a different frame type (first byte `a1` instead of `a0`, bytes 1–3 zeroed). They appear only at
the moment the transmitter stops sending its search frames and the link starts. This is consistent with a bind
completion / hand-over frame. The data shows when it appears; it does not establish its meaning.

## 4. Why the autonomous loop abstained from everything

The loop asks the follow-up planner for experiments. The planner takes capture settings only from trustworthy
findings, and needs a trustworthy **sync**. The XN297 path records its sync as the chip preamble in `fast_family` /
`fast_framing`, not as a `sync` finding, so the planner found none. Every experiment (timing, fields, byte roles,
inner check) abstained with "no trustworthy sync".

**Corrected:** `followup.evidence` accepts the XN297 chip preamble as the sync when the session has a validated
XN297 cell (checked in `test_c1_hw_s03`).

## 5. Against the archived F35 research (validation only; nothing is used by the discovery code)

| Discovered blind in S03 | Independent reference | Agreement |
|---|---|---|
| bind address `c7953cbba5` (5 bytes, scrambled, enhanced) | upstream MULTI `SGF22_nrf24l01.ino`: `XN297_SetTXAddr("\xC7\x95\x3C\xBB\xA5")`, `XN297_SCRAMBLED`, enhanced payload | same address and framing |
| bind on ch 28 | SGF22 J20/T28 bind channel 28 | same channel |
| 1 Mbit/s | SGF22 `XN297_1M` | same |
| frame interval class about 4,000 µs | the stock F35 cadence of about 3,970 µs (the user's F35 work) | consistent |
| link payload 9 bytes, bind payload 8 bytes | SGF22 `PAYLOAD_SIZE 12` (MultiProtocol's own transmitter) | differs: the stock F35 transmitter is not the MULTI implementation |

## 6. Preserved and re-analysed

- Originals untouched (PC and fixture, hashes checked).
- The re-analysis above uses only the fixture.
- The fixes are in the engine for the next session, not applied to this session's stored result.
