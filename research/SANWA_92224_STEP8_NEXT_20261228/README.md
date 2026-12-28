# Sanwa FHSS-1, 92224: from Step 8 to a module identity (28 December 2026)

**Status: Unresolved.** The logs have been read. The binds in the plan have not been run.

**Read first:** [`PLAN.md`](PLAN.md). It is the path from the identities already tried to a rule a module can use, and the stop at each failed step.

[`NEXT_EXPERIMENT.md`](NEXT_EXPERIMENT.md) is the earlier comparison, kept as a record. Its choice, rebind `0xA5` at multiplier 13, is superseded. Page 25 had already bound that identity on multiplier 13.

The identity bytes are recomputed by [`analysis/plan_ids.py`](analysis/plan_ids.py). The earlier scores are [`analysis/score_next.py`](analysis/score_next.py).

## What this does not contain

The raw Step 8 capture is not in this repository. Captured-radio maps are in raphaelcoeffic/mpmv2, commit `6b494da`, `tools/sniffer_web/index.html`. They are not copied here.

Documentation in this folder is CC BY 4.0. See [`LICENSE-docs.md`](../../LICENSE-docs.md).
