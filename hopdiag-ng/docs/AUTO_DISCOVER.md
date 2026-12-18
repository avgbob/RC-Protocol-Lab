# AUTO DISCOVER

AUTO DISCOVER is a passive, receive-only successor to MultiProtocol's XN297Dump AUTO mode. It is not given the
transmitter's address, packet length, channels or family. It finds them from the instruments' own measurements, says
how each result was obtained, and stops at what the evidence supports.

**Status: tested in SIMULATION only.** The emulated bench (`sim/bench_emulator.py`) is driven by the production SGF22
driver's real frames. It has **not** yet run against the real F35 transmitter, and no hardware discovery is claimed.

## 1. What was reused from Raphael's Sanwa workflow

Sources audited (mpm-v2 `cb6da60`): `tools/sniffer_web/index.html`, `src/core/bench.c`, `docs/bench.md`.

| Raphael's method | Where | HOPDIAG-NG use |
|---|---|---|
| `rssiscan` off/on survey with an operator prompt between runs | web sniffer, `sanwaCh()` | Step A. Same rules generalised: peak rise ≥6 dB, busy gain ≥1 %, local maxima within ±2 channels, spacing ≥3 channels. Not limited to Sanwa's channel set |
| `rssitrace` burst timing | web sniffer | Step B. Confirms candidates: fewer than 3 bursts means energy only (Wi-Fi and similar are dropped). Gives burst length and interval, and scores the PHY families by airtime |
| `rxraw` with a sync pattern and carrier sense | `bench.c` | Step C. Sync on the XN297 preamble + address-start pattern `0c710f55`. The raw bits are then decoded on the host under every framing hypothesis |
| `@mark` operator prompts | web sniffer | Prompts plus markers written into the transcript (`!text` / `mark text`), never sent to the dongle |
| Band sweep | web sniffer | Step A survey over 0–83 |
| `fhrx` hop follower | `bench.c` | **Not used.** It follows FASST, not XN297. Membership is measured per channel instead (step E) |

The engine does not assume that an energy trigger yields whole packets. A packet counts only when a sync is found and
the CRC checks under a stated framing hypothesis.

## 2. Pipeline

| Step | Method | Output label |
|---|---|---|
| A survey | `rssiscan` with TX off, then on | MEASURED energy per channel. Candidates are energy only, not decoding |
| B timing | `rssitrace` on each candidate | MEASURED bursts. Candidates without bursts are kept as `energy_only_not_confirmed` |
| C framing | `rxraw` + blind decode, per testable PHY family | MEASURED CRC-valid frames. Ambiguous standard-mode hypotheses are listed, and results below chance level are rejected |
| D address | from step C | MEASURED address, with frame count and `discovered` status |
| E membership | `xn` decode with the recovered address on every confirmed candidate, instruments in parallel | MEASURED |
| F order | slot phase of first arrivals, single instrument only | INFERRED. UNRESOLVED with several instruments until a clock map exists |
| G streams | length, role (initiator / response within the reply window), payload clusters | role INFERRED |
| H fields | per-byte classification; Grok engine sequences with degenerate counters removed | MEASURED / DERIVED |
| I identity | candidates from address / payload relations | INFERRED |
| J signatures | `autodiscover/signatures/*.json` | match level, with agree / differ / unobserved |
| K next experiment | minimax over the signature hypotheses, excluding experiments already done | plan only. Active experiments are refused without authorisation and TX capability |

Match levels: `exact_known` (every signature property observed and equal), `consistent_known_incomplete` (everything
observed agrees, but something is unobserved, such as bind), `related_variant`, `compatible_framing`, `no_match`.

## 3. Family coverage on the current instrument (mpm-v2 bench, ZBDongle-P)

| Family | Blind-testable now | Reason |
|---|---|---|
| XN297 / XN297L enhanced, 1 Mbit/s | yes | `rxraw` + host decode. Equivalence-tested against `frame.c` |
| XN297 standard, 1 Mbit/s | yes, with ambiguity | A single frame cannot separate address from payload, so nested hypotheses are reported |
| XN297 250 kbit/s | yes (scored by airtime, then tried) | Same path at 250k |
| NRF24 / ESB | no | No nRF24 preamble-sync hypothesis set in the host decoder yet. The bench can receive ESB with a known address |
| HS6200 / RF2500 | no | Framing not implemented host-side |
| CC2500 (FrSky, etc.) | no | Needs a CC2500 sync-word preset and a 2-FSK decode path. Not demonstrated on the bench |
| A7105, CYRF6936 (DSSS) | no | No suitable PHY on the CC2652 bench. DSSS despreading is not available |
| FASST / FASSTest / T-FHSS / S-FHSS / Sanwa | partial (upstream) | Raphael's sniffer covers these with its own tools. Not wired into AUTO |

None of these gaps calls for a dongle firmware change yet. The first gaps are host-side decoders.

## 4. Simulation results (blind: ground truth withheld from the engine, used only for scoring)

| Scenario | Instruments | First valid packet | Summary | Recovered | Not recovered / labelled |
|---|---|---|---|---|---|
| F35 flight | 1 | 9.2 s | 19.5 s | 4 hop channels 12/27/42/57, address `550800b1fd`, enhanced XN297 1M, period 3970 µs, 2 per dwell, order 12→57→42→27 (cyclically correct), 1-byte response stream, signature SGF22/F35 `consistent_known_incomplete` | order INFERRED; bind unobserved; next = bind capture |
| F35 flight | 2 | 9.1 s | 14.4 s | same | order UNRESOLVED (no clock map) |
| F35 bind (aircraft off) | 1 | 7.4 s | 10.0 s | bind channel 28, address `c7953cbba5`, beacon, signature F35 `consistent_known_incomplete` | next = timing capture |

- Times are wall-clock with the emulator running ×25. Real-time duration on hardware is expected to be roughly ×25
  longer and will be measured.
- In every run three Wi-Fi-like channels (3, 19, 7) were rejected as energy only.
- False identifications: none.
- Incorrect conclusions: none.
- Abstentions: order with two instruments; identity candidates.

Tests: `host/tests/test_auto_blind_sim.py` and `host/tests/test_hdng_auto_cli.py` (operator CLI end to end with all
exports).

## 5. Operator use (real dongles, passive)

```
python host/hdng_auto.py --mpmv2 <mpm-v2 checkout> --port COM7 [--port COM8] --out <folder>
```

The program asks for TX off, then TX on, then runs alone. It writes a new `AUTO_<date>_<time>` folder (never
overwriting anything) containing:

- `transcript_dongle<N>.log`: every line, flushed;
- `session.json` and `report.json`;
- `report.txt` (XN297Dump style);
- `packets.csv` and `packet_streams.csv`;
- `dashboard.html`;
- `capture_package.zip` with all of the above.

## 6. Known limitations

- Hardware-unvalidated. The real stock F35 has only been captured with a supplied configuration (bind ch 28 and
  flight ch 27).
- Order recovery needs one instrument (slot phase) or a fitted clock map. Two instruments without one give UNRESOLVED.
- One XN297 channel per instrument at a time. Membership coverage scales with the number of dongles.
- The Grok engine's timing module assumes full channel coverage, and its sequence module reports degenerate counters.
  Both are filtered in the pipeline. The vendored engine is not modified.
- No active experiments: the bench adapter refuses every transmitting command.
