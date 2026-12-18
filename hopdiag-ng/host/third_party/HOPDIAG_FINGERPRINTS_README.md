# Vendored: Grok's HOPDIAG protocol fingerprint package (unmodified)

- Source: avgbob/RC-Protocol-Lab, branch `research/hopdiag-protocol-fingerprint-db`,
  commit `7523828ae0399ce21853234f0afef73b0c96145c`, directory `research/HOPDIAG_PROTOCOL_FINGERPRINT_DB/`.
- `hopdiag_fingerprints/`: the Python package, byte-identical to upstream (see `hopdiag_fingerprints.SHA256`; each
  hash equals the entry in `hopdiag_fingerprints_db/GROK_SHA256SUMS.txt`, copied from the source directory).
- `hopdiag_fingerprints_db/`: the generated database and Grok's provenance file, unmodified.
- Grok's branch is untouched; changes to this package belong upstream on that branch, not here.
- HOPDIAG-NG uses it through `host/blindrf/fingerprint_bridge.py` (decoder hypotheses with false-positive control).
