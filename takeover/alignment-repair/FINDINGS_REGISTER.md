# Findings register

| ID | Severity | Evidence | Current handling | Remaining uncertainty |
|---|---|---|---|---|
| IV-F016 | High | A048 tail variability and `initial_reproduction.log` | Protocol-decoded fingerprint replaces whole-buffer equality | Physical two-receiver accuracy untested |
| IV-F017 | High | `drift_reproduction.json` and short observation window | Engine reports no drift and bounds validity to observed interval | Physical timestamp error unknown |
| A-AMB | High | Repeated A0 values and synthetic alias test | Competing candidates enumerated; ambiguous result fails closed | Coincidental unique payloads and longer sequences need challenge |
| A-MANIFEST | Gate | Takeover baseline manifest check | Unchanged by this branch | Primary Claude must refresh USBCTL comparative manifest |
