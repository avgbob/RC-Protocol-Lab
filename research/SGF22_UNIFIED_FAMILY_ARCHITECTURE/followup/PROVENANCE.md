# Follow-Up Provenance & Toolchains

- **Baseline Commit Audited:** `6d7f38124ee834a1ce6229e8363d5bdcf7732c89`
- **Frozen Prediction Commit Verified Unchanged:** `b4797176c4c78320aad63ce9ea9ad7b1698b9805` (`P51_A160_FROZEN_PREDICTIONS.md` SHA-256: `3af78d59ef52b0a8872e7c1abfe941312d5c5813025cee38ab75579192cbd262`)
- **Pinned MultiProtocol Toolchains Used for Target Builds:**
  - `arduino-cli 0.32.2`
  - `multi4in1:STM32F1@1.3.1` (`xpack-arm-none-eabi-gcc 8.3.1-1.4`)
  - `multi4in1:avr@1.1.1` + `arduino:avr@1.8.8` (`avr-gcc 7.3.0-atmel3.6.1-arduino7`)
- **MultiProtocol Source Archive:** Read-only archive of `origin/test/f35-v13-integration-20261218` unpacked into disposable `/tmp/mpm-real-builds`.
- **Safety & Isolation:** Zero modifications to `main`, PR #1231, production firmware, releases, or upstream MultiProtocol source. No hardware flashed; no public posts made.
