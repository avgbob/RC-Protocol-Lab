# Recorder correction change manifest

| Rank | Change | Evidence | Limits |
|---|---|---|---|
| Proven defect | Duet continuous reader and module-clock boundaries integrated from `2fe1726` and `407bdfa` | Old-reader stall and pre-prompt contamination reproduced in Duet simulations and original P-51 replay; corrected segments pass | Live receiver firmware unchanged; no new hardware run |
| Proven defect | `ReaderLink.close()` closes its raw-store file | Packaged Windows test could not remove its temporary directory before the fix; `test_ng_readerlink.py` then passed | Host resource fix only |
| Proven defect | Runner reconnect reuses Duet's reader/store and verifies the module again | Source path would otherwise open a second append handle with reset sequence and epoch; focused reconnect test passes | Hardware cable-loss recovery remains untested |
| Proven defect | Contributor Good verdict gated on integrity | P-51 capture metadata records USB loss alongside usable payloads; focused gate tests pass | A partial recording may still contain valid observed frames |
| Supported correction | Separate malformed, bad-byte and timestamp-reversal counts added to Stage 2 segment loss | Synthetic test checks all counts separately from module drop counters | Host serial-driver overrun is unobservable; reported unknown |
| Supported correction | Bind/control/short-reply frame classifier and bounded transition analyzer | Both original P-51 bind captures replayed; R2 yields 480-us empty ACK, two post-ACK A0, nine A1 observed, 51 response; synthetic complete-cycle timing check | Reply direction and missing A1 slot inferred; exact A1 count unresolved; clock fit is host-relative |
| Supported correction | Once family channels are checked on the air, only those channels enter the guided hop ranking; other CRC-valid receptions stay in the findings | P-51 ch20/37/53 artifact case and focused ranking test | This does not infer a new hop order from the recorder's sequential sweep |
| Proven helper defect | Stage 2 `RxConfig` uses its RF threshold for `rxraw` rather than the channel number | Focused command assertion checks `ch 36` and `rxraw 32 75` separately | The live engine uses its own request builder |
| Packaging | Candidate version 0.5.3, `capture_ng` included, same 0.3.1 firmware, one launcher and one export ZIP | Package hash and extracted-package checks | Package test is simulated; no hardware claim |

No production F35 transmitter firmware, receiver firmware, serial protocol,
or general HOPDIAG-NG development branch was modified.
