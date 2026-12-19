# Grok's independent acceptance suite (cfa5d7d) re-run at RX head 5f24d26

Evaluator and fixtures: `origin/research/hopdiag-independent-acceptance` @ `cfa5d7d`, unchanged. Evaluated tree:
`git archive 5f24d26733f6a2492d7d9648fce1233d1f847e12 hopdiag-ng`. Phase 1 froze `PREDICTIONS.json`
(SHA-256 `0fe0b3f5de9ed4472a19406d99e598aff692823bba6944cacac3720378d1f8ce`) before Phase 2 opened the sealed truth;
metrics SHA-256 `b21528e2938502d88bebd9d36e72038070009bc26408b99d2ae7216f0b28e3be`.

Saved before any engine change made in response to the suite. From now on the disclosed fixtures are regression
tests, not independent held-out evidence.

| Gate | Grok's run (20e68fc) | This run (5f24d26) |
|---|---|---|
| 1 correct identifications | 0 / 2 | 0 / 2 |
| 2 false identifications | 1 (ACC-10 -> Q303) | 1 (ACC-10 -> Q303) |
| 3 abstentions | 9 / 10 correct, over-abstention 2 / 2 | same |
| 4 discovery completeness | 0.447 | 0.447 |
| 5 evidence integrity | 4 fixtures with a failure | 4 (2 provenance, 2 unevidenced MEASURED) |
| 6 instrument limitations | 9 / 12 | 3 / 4 limitation fixtures correct |

The fixes between 20e68fc and 5f24d26 (P0-1 corpus-gap evidence, QA defects, hypotheses/4 period rule) did not change
any gate: none of the suite's failures was in those areas.
