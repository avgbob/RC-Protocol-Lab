# Reproducibility

The full instructions are in [`research/F35_SGF22_FINAL_20261217/README.md`](research/F35_SGF22_FINAL_20261217/README.md). In short:

```bash
cd research/F35_SGF22_FINAL_20261217
bash analysis/reproduce_audit.sh /tmp/f35_audit   # verifies checksums, extracts raw data, re-runs every audit step (python3 stdlib, ~1 min)
```

- **Firmware source.** The bench diagnostic firmware source is in `firmware/` as a git bundle and a patch series on top of V11 from the public fork (commit IDs: `firmware/COMMIT_ID_MAP.tsv`). Rebuilding `HOPDIAG341_USB.bin` reproduces SHA-256 `b543dba4…` exactly.
- **Experimental V13.** Build and validate it from [`sayzon-f35-v13-experimental`](https://github.com/avgbob/DIY-Multiprotocol-TX-Module/tree/sayzon-f35-v13-experimental) with `tools/f35_v13_validation/run_validation.sh` and `tools/f35_v13_build/build_v13.sh`. The build script first reproduces the released V11 binaries byte for byte.
- **What cannot be reproduced from here.** Physical bench runs need the aircraft, an IRX4 Plus and a Q X7. Flight behaviour has not been measured.
