# HOPDIAG — Automated Protocol Fingerprint Database

Deterministic, machine-readable RF protocol fingerprint database, offline bitstream decoder library, and similarity engine extracted from upstream `pascallanger/DIY-Multiprotocol-TX-Module` (pinned commit `85810ab2a5cf90950368b2d89505864676cbc62d`).

- **Zero external dependencies** (pure Python 3 standard library).
- **Zero LLM / neural network required** during extraction, decoding, similarity ranking, or experiment selection.
- **107 protocols / 280 subtype records (242 explicit subtypes)** across NRF24L01, CC2500, A7105, CYRF6936, dual-chip `NRF24L01_OR_CC2500`, and SX1276.

## Quick Start

```bash
# Run full unit test suite (17 tests)
python3 -m unittest discover -s tests -v

# Regenerate database from an upstream DIY-Multiprotocol-TX-Module checkout
python3 -m hopdiag_fingerprints.cli extract \
  --upstream-dir /path/to/DIY-Multiprotocol-TX-Module \
  --out-dir database

# Run AUTO_SCAN_01 validation (drop AUTO_SCAN_01*.log into fixtures/auto_scan/ to ingest raw packets)
python3 -m hopdiag_fingerprints.cli validate-auto-scan \
  --db database/protocol_fingerprints.json \
  --log-dir fixtures/auto_scan \
  --out validation/auto_scan_01_results.json

# Verify SHA-256 checksums
sha256sum -c SHA256SUMS.txt
```

## Directory Layout
- `database/`: Versioned `protocol_fingerprints.json`, `protocol_fingerprints.csv`, `database_summary.json`
- `hopdiag_fingerprints/`: Pure-Python extractor, offline `decoders/` library, similarity engine, `AUTO_SCAN_01` validator, public `api.py`, and `cli.py`
- `tests/`: Independent `unittest` suite
- `validation/`: Measured `auto_scan_01_results.json`
- `fixtures/auto_scan/`: Drop-in directory for raw `AUTO_SCAN_01*.log` files
- Specifications: `FINGERPRINT_DATABASE_ARCHITECTURE.md`, `EXTRACTION_SCHEMA_AND_PROVENANCE.md`, `OFFLINE_DECODER_LIBRARY_SPEC.md`, `SIMILARITY_ENGINE_SPEC.md`, `AUTO_SCAN_01_VALIDATION_REPORT.md`, `CLAUDE_INTEGRATION_SPEC.md`, `PROVENANCE.md`
