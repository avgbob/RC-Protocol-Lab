# irx4_rx 0.2.1-candidate: Arduino linkage correction (19 Dec 2026)

**Finding (Codex, `codex/hopdiag-tx` 90a096b, `results/irx4_build_b51f266/HANDOFF.md`):** the source at b51f266 does not
compile with Arduino CLI 1.5.1, `multi4in1:STM32F1@1.3.1`, FQBN `multi4in1:STM32F1:multistm32f103cb:debug_option=native`.
`irx4_rx.ino:86` and `:93` fail with "expected unqualified-id before string constant": Arduino's preprocessor generates
`static extern "C"` prototypes for the two file-local USB ring helpers.

**Correction applied:** `static` removed from the definitions of `out_free` and `out_flush`. Bodies are unchanged and
nothing else is touched. Receive-only behaviour is unchanged: `hdrx.c` (guard, commands) and `hdrx.h` are not modified,
and the firmware simulation, CYRF bind and identification tests pass unchanged.

**Source identity with the verified trial:**
- The corrected `irx4_rx.ino` with CRLF line endings has SHA-256
  `a923ac938756f6d6b941af52a326577fb98e8dbb4e5b1d5afe477319c0bcce1c`. That is exactly the source of Codex's diagnostic
  compile.
- That compile succeeded: 25,960 of 120,808 flash bytes, 5,840 of 20,480 RAM bytes, zero warning lines.
- The unsigned inspection image has SHA-256 `05b46c39c6f53c90e83029bc1aa0d0ca57f8da751b3c22383433bf3877829a86`, initial
  SP `0x20005000`, reset vector `0x080046a1`, and no MultiProtocol footer.
- `hdrx.c` and `hdrx.h` are unchanged (CRLF SHA-256 `f9903171…` and `f329bab5…`, as in Codex's manifests).

**Still required (operator, Windows):**
- Rebuild from this commit with `tools/build_irx4_candidate.py`. With the same CLI and core versions, the image is
  expected to be `05b46c39…`; any difference is recorded, not ignored.
- The image is an inspection artifact. No binary is published here, and nothing has been flashed.
- Hardware validation follows `docs/hardware/IRX4_VALIDATION_SEQUENCE.md`, separately from the contributor recorder
  (which uses the existing XN297Dump debug firmware).

Codex's manifests contain build paths under a Windows user profile. They are not copied here.
