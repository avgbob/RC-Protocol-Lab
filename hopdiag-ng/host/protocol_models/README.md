# Protocol model census

`census.json` is a deterministic inventory of the existing pinned MultiProtocol fingerprint extract (`build_census.py`). It contains all 107 protocol declaration records and 280 subtype records. Repeated FrSkyR9 and Futaba declarations remain separate protocol records; their subtype records are associated once.

`extractor_hints` are search aids, not verified algorithm classifications. Entries retain `unknown_or_unsupported` until an exact source function is reviewed. `reviewed_subtype_scope` limits each classification to the reviewed variants. The extract's Bayang hop entry, for example, captures a constant bind channel but misses the computed operational channels. `SOURCE_EXTRACT_ONLY` does not establish behavior of a stock transmitter.

The pinned source commit is recorded on each row. Run `python host/protocol_models/build_census.py` from `hopdiag-ng` to reproduce the JSON.

