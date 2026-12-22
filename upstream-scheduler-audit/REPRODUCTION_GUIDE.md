# Reproduction guide

From a checkout of `research/upstream-scheduler-audit`:

```
cd upstream-scheduler-audit/repro
python3 -m pip install -r requirements.txt   # pyelftools==0.32 capstone==5.0.6
sh run_all.sh
```

`run_all.sh` compiles `scheduler_host.c` and `usa_d_xn297.c` (with `-fsanitize=address,undefined`) and expects `failures 0` from both. It then rewrites:

| Output | What it is |
|---|---|
| `logs/scheduler_host.txt` | Host-model transcript |
| `logs/usa_d_bound.txt` | Index-only model of the enhanced reader |
| `logs/usa_d_xn297.txt` | Pristine reader under ASan: round trip, short packets, oversize, matrix, HOPDIAG |
| `logs/usa_d_xn297_asan_raw.txt` | First-run child transcripts, including the stack-buffer-overflow abort |
| `logs/image_sequences.json` | Capstone scan of the 14 ELFs plus the lab TFIX1 ELF |
| `logs/hopdiag33_reanalysis.json` | The 3.3 log, sha256 and the four events |
| `logs/long_returns.json` | Upstream returns ≥ 15000 µs |

The ELFs and the tar must be present at the paths baked into `analyze_evidence.py` (they are on this branch, under `research/F35_SGF22_FINAL_20261217/` and `p51-v13/consolidated-build-r2/`). Period scan needs a clone of upstream; the default path is `/tmp/audit/DIY-Multiprotocol-TX-Module`. Override with `python3 analyze_evidence.py periods --upstream <clone>`.

No arm compiler, no Unicorn, no serial device.

Upstream lines cited in the documents were read at `bcf063c45aa8204437ae3fbd6a1633e03b2aaad1`. If HEAD moves, re-blame `Multiprotocol/Multiprotocol.ino` lines 757–769 before quoting them.
