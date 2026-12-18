# AUTO_SCAN_01 Raw Log Drop-In Directory

The raw `AUTO_SCAN_01.log` through `AUTO_SCAN_01(10).log` capture files were not present in `RC-Protocol-Lab`, GitHub issues/PRs, or the local workspace at the time of publication, so no synthetic log files were fabricated.

To run full offline packet/CRC decoding on the real cumulative logs:
1. Place `AUTO_SCAN_01.log` through `AUTO_SCAN_01(10).log` in this directory (`fixtures/auto_scan/`).
2. Run:
   ```bash
   python3 -m hopdiag_fingerprints.cli validate-auto-scan \
     --db database/protocol_fingerprints.json \
     --log-dir fixtures/auto_scan \
     --out validation/auto_scan_01_results.json
   ```
