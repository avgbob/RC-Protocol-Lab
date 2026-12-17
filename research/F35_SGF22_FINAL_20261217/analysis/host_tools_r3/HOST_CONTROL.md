# HOPDIAG3.2: computer control over the module's USB port

The USB build accepts commands on the same native USB serial port that carries its log. The PC sends commands and records; the STM32 keeps the whole experiment state machine and all RF timing.

**Not needed for PC control:** the Lua script, sensor discovery (AccX/AccY/AccZ/Curr), GV7–9, or the CH14–16 mixes.

**Still needed:** the radio, running the F35 model. It feeds the module's channels, and its **throttle stick is the safety interlock**: START and INIT are refused unless it is at minimum, and inside an INIT window it is the only throttle source.

## Using it

```
py -m pip install pyserial
py hdconsole.py COM4 --name bench-2026-12-17
```

Use the console *instead of* `f35hd_logger.py`, because only one program can open the COM port. The console records every received line, every sent command and every experiment under `lab\<name>\`.

**Minimal START / STOP / status:**
```
hopdiag> status
hopdiag> set mode LIVE
hopdiag> set ident OWN
hopdiag> start
hopdiag> watch 20
hopdiag> stop
```

**Gated initialisation:** type `init`.
1. The console asks you to confirm the motors are physically disconnected; type `YES`.
2. The firmware opens a 15 s window, refused unless the module is idle and linked and the radio throttle is at minimum.
3. You give the small throttle step on the radio and return it to minimum. The module passes your throttle but never above byte 51 (20 %), and nothing outside the window.
4. You move the sticks and answer whether the surfaces respond. In IDLE the sticks are passed through, so you can check.

The answer is recorded per identity. A bind records "not activated"; link loss, re-acquisition or a controlled gap record "unknown". Activation is never assumed.

**Experiments:**
- `run P_own_active`, or any other catalogue entry, runs one bounded experiment. Ctrl+C cancels it and stops the firmware.
- `runcfg 10 mode=P ident=OWN rounds=12` runs an ad-hoc configuration.
- `next` shows the experiment that would separate the most remaining receiver models.
- `auto 6` runs the closed loop: explore, then a declared confirmation, then update the models.

## Scripting (closed loop)

```python
import hdlab, hdadaptive
link = hdlab.Link(hdlab.SerialPort('COM4'), 'lab/raw.log')
hd = hdlab.HopDiag(link)                               # ask= and notify= callbacks for human steps and messages
lab = hdlab.Lab(hd, 'lab', 'investigation-1')
res = lab.run('P-before-activation', dict(mode='P', ident='OWN', rounds=10, order=2),
              purpose='payload effect, not activated', max_minutes=15, needs_activation=False)
print(res['verdict'], res['valid'], res['validity'])    # plus res['trials'], ['contrasts'], ['events'] ...
alive, log = hdadaptive.investigate(lab, max_runs=6)
```

Each run is saved as `lab/<investigation>/NNN-name/`:
- `config.json`: configuration, purpose, role (exploratory or confirmatory), the models it separates, the decision rule;
- `lines.txt`: every firmware line during the run;
- `result.json`: trials, contrasts, verdicts, probes, events, status before and after, explicit validity list.

`journal.jsonl` records every decision: what was chosen and why, what was declared confirmatory beforehand, which models were removed, any unexplained outcomes, and the family-wise error bound.

**Adaptive rules**
- Predictions for every catalogue experiment are fixed in `hdlab.CATALOG` before data.
- Each experiment is run at most once as exploration and once as confirmation.
- Models are removed only when a declared confirmatory repeat gives the same outcome.
- An inconclusive result, or a "no effect shown" result without equivalence, removes nothing.
- A confirmed outcome that no model predicts is flagged for you rather than used.

Simulated check: the loop identified a payload-change receiver and a payload-content receiver correctly; a null receiver eliminated no payload model (not shown equivalent at 10 rounds).

## Protocol

**PC → module:** one line per command, `<seq> <VERB> [ARGS]*XX`, where XX is the hex XOR of every character before `*`.

**Module → PC:** exactly one acknowledgement per line, `Z,<logseq>,<seq>,OK|ERR,<detail>`.
- A repeated `seq` is acknowledged again but not executed twice, so the PC retransmits safely.
- Lines without a checksum or with a wrong one get `ERR`; lines over 63 characters get `LINE_TOO_LONG`.

| Verb | Effect |
|---|---|
| `PING` | firmware version |
| `STATUS` | `J` line at the next slot: state, configuration, progress, error, verdicts, activation, INIT window, anchor, counters |
| `SET mode/ident/order/timing/rounds/comp/passes/gap N` | same validation as the radio (range, refused while running) |
| `START`, `STOP`, `RESET`, `RETRY`, `OWN` | as the radio menu |
| `BIND N` | bind identity N (0–11) while idle |
| `MOTORS_DISCONNECTED CONFIRMED` | operator statement, valid 30 s, needed for `INIT` |
| `INIT` | opens the gated window (idle, linked, radio throttle low, fresh confirmation) |
| `ACT YES` / `ACT NO` | what the operator saw on the surfaces |
| `TOURS 0` / `TOURS 1` | stop or resume the per-tour `W`/`U` lines (everything else is always sent) |
| `DUMP` | re-send the stored trials, one per slot, then `Z,..,OK,DUMP_END` and a status line |

**Real-time safety:**
- Commands are read only after LISTEN, with the radio powered down, in the calibration console's input path: at most 64 bytes and one command per slot.
- Status and dump output is emitted on following slots, never in the same call as the command.
- Any SEND deviation over 50 µs is still counted, logged and invalidates the affected trial or probe. A command that disturbed timing would show in the log.

## Payload policy (3.2)

**Automated modes** (A–F, X, S, M, P) send deterministic neutral controls: aileron, elevator and rudder all byte 128, throttle 0. The radio sticks never reach the air there.

**LIVE** passes the sticks (Comp/Payload = 0) or sends neutral (1). **T** and **idle** pass the sticks.

**Mode P** (5 conditions, random order per round, minimum 9 rounds):
- constant neutral;
- constant non-neutral (elevator +40);
- elevator alternating ±40 on every packet;
- alternating on the anchor's packets only;
- alternating on the non-anchor packets only.

Throttle, timing, sequence, PID and address are unchanged. Every transmitted payload byte is logged (`U` lines) and the analyzer checks each one against its condition. Each trial also carries:
- radio-stick activity;
- telemetry frames sent;
- scheduler deviation;
- migrations;
- activation state at start and end.

These let the analyzer exclude timing, UART traffic, address and anchor migration as explanations.

## Known issues and test coverage (3.2)

- **Regression 121/121 excludes the radio-UI INIT scenario.** The scripted test (`sim_run.py init`) drives INIT through the Q X7 script's confirmation screen. It **hangs** in its later, long scripted session phase, and was **excluded** from the 121/121 result.
  - Its first part ran. It found and fixed one bug (the script's INIT follow-up variable was declared after use). After the fix, the refusal checks still passed: no motors confirmation, throttle not low, window timing.
  - The radio path to INIT is therefore **not verified**.
  - INIT over USB **is** verified in simulation: refusals, the 20 % cap, close on return to minimum, the 15 s limit, zero throttle outside the window.
- **The radio interface on the bench** stayed at `CALIB..` / `cmd 0 rej` under 3.1. It is optional and not needed for USB control. It has not been debugged.
- **Not bench-tested:** USB command handling on the STM32. The first bench step is the minimal STATUS / SET / START / STOP check below. The `H` line's overrun counter must stay at 0.

## HOPDIAG3.4 additions (separate build; 3.3 preserved)

Version `hopdiag 3.4-usb`. Modes X, S (default), P and M produce byte-identical T/V/R/C records to 3.3 in the simulator
(same seeds). Production firmware, V11, V12 and PR #1231 untouched; every change is inside `F35_HOPDIAG`.

| Verb | Meaning | Limits |
|---|---|---|
| `IDENT3 <id0> <id1> <id2>` | custom identity (hex bytes) for ident **13 = CUST**; 12 stays REFS | idle only; hop row = (id0 + id2) % 5 as the module computes it; id1 enters the flight address and the bind packet |
| `SET comp 2` (mode S) | **targeted retain**: 2 conditions per round, 0 = no-cut control, 1 = keep `TMAP[anchor rank]` | min 1 round; host-scored (verdict 32) |
| `TMAP k0 k1 k2 k3` | kept frequency rank (0..3) for anchor rank 0..3; 8 = keep nothing (blackout), 9 = no cut | idle only |
| `SR cutlen phase probe gapms` | retain-one cut: length in slots (0 or 8..2000), start slot after the measurement start (0..63), probe interval (0 = the kept channel in its own slots; 1..64 = the kept channel once every N slots in any slot position, others suppressed), frozen gap in ms (0..5000) inserted at the first tour boundary at or after the cut start; cutlen 0 = frozen gap only | idle only; the measured window grows to phase + cutlen + 256 slots when needed |

- `bindid CUST` (host) uses the IDENT3 bytes and verifies telemetry on row (id0 + id2) % 5.
- Trial-summary (T) formatting now runs in seven short steps, one per service call, from a snapshot taken at the end
  of the trial (no single service call carries the whole cost inside the RF schedule). Any pending line is flushed when
  a session enters scoring or stops.
- Trial store reduced from 160 to 128 records (stack headroom; mode X 4 rounds x 32 still fits).
- In probe mode the T-line anchor statistics count by the slot's native rank; use `f35sr_analyze.py` (per-slot records)
  for probe trials.

New log line `D` (retain-one cut definition, one per trial, after its T line):
`idx, comp, cond, anchor rank at staging, kept (0..3, 8 none, 255 no cut), cutlen, phase, probe, gapms`.
`B` lines carry the middle identity byte as a last field.

## HOPDIAG3.4.1 additions (separate build; 3.4 and earlier preserved)

| Command | Console / agent | Python | Effect |
|---|---|---|---|
| `ROW <0..4\|A>` | `row R` | `hd.row(r)` | Hop row for the **custom identity** (ident 13). `A` = derived row `(id0+id2)%5` (8-bit sum), the default. Identity bytes, bind payload, flight address `55 id0 id1 id2 crc` and its checksum are unchanged. Applied at the next tour boundary, no rebind. Accepted when idle, done, paused or in LIVE; refused during a measurement session (`REFUSED ROW BUSY`) and for out-of-range values (`ERR,SYNTAX`). Ignored for preset identities (ack says `CUST inactive`). |
| - | `bindrows R1 R2 [BLOCK_S] [CYCLES]` | `hd.bind_rows([r1, r2], block_s, cycles)` | One bind and **one** aircraft power cycle of the custom identity, then alternating blocks R1, R2, ... (default 10 s, 2 cycles). Each block: ROW, module throttle step (INIT AUTO, motors confirmed by the operator at the start), neutral LIVE, replies counted per transmitted channel after the F record shows the row in force. Result: responding rows; both or neither = UNRESOLVED. |
| - | `bindid CUST` | `hd.bind_identity('CUST')` | Verification now expects the configured row: the override if set, else the 8-bit derived row. |

New log records (appended types; existing records unchanged):

- `F,tour,ident,id0,id1,id2,crc,row_derived,row_override,row_tx,c0/c1/c2/c3`: identity and row in force. Written at every identity change, row change and session start. `row_override` 255 = none. Channels in table order.
- `L,tour,gap_us,wake_lead_us,resume_dev_us,channel,tx_complete,tx_us`: first transmission after every frozen gap. `tx_complete` 1 = TX_DS seen, 0 = TX-complete timeout. `tx_us` is poll-resolution TX-complete time (65535 = timeout).
- `J` status gains `id=`, `row_derived=`, `row_ovr=`, `row=`.

Frozen-gap radio wake:
- The last 5 ms of every frozen gap is returned as a separate wake chunk. The glue clears the radio status flags, flushes the TX FIFO and sets `CONFIG = PWR_UP` (PTX). No payload is written.
- On this module CE is not under firmware control: `NRF_CE_on/off` are empty macros for the STM32 board, so CE is held active by the hardware. With CE active, PTX and an empty TX FIFO, the nRF24L01 sits in standby-II and emits nothing until `F35_send_control` writes the next payload at the scheduled instant.
- Total gap, resume instant, frozen sequence and PID are unchanged. Gaps of 5 ms or less are one wake chunk.
- The TXTO validity check is unchanged.

Analyzer: `f35sr_analyze.py --full-ident` writes the full identity (e.g. `080292`) as `ident`. The default keeps id2 for older scripts; `ident_full`, `tx_row`, `row_derived` and `row_override` are always written. Grouping never merges identities that share id2. `f35sr_gapscan.py` adds `resume_code` and the L-record fields.
