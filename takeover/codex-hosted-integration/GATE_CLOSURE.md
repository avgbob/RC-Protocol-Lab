# Acceptance gate investigation

## Host harness

The original focused test fails identically on the untouched takeover worktree and the integrated branch. `trace_unusual_reply.py` produces byte-level and parser traces in `logs/unusual-trace-baseline.log.gz` and `logs/unusual-trace-integrated.log.gz`; the outputs match. RX7 identity is `(9,19)` and 504 control sends occur in 2,000,000 modeled microseconds. A one-byte response encodes to `bee7afc000` and all 504 `OP_REPLY` records report length 1. A two-byte response encodes to `b867a4dffe40` and all 504 records report 255; the summary has zero unusual-length entries and 504 CRC-fail entries with `data_loss=false`.

The simulator's aircraft generated the intended two-byte air frame. `F35_process_status` in `SGF22_nrf24l01.ino` calls `XN297_ReadEnhancedPayload(packet_in, 1)`, while `XN297_ReadEnhancedPayload` reads `len+2` bytes. The one-byte receive contract means the firmware cannot report the longer frame's length as 2. The historical test incorrectly expected that unsupported frame to reach the log parser as `OP_REPLY,2`. The parser itself does classify a syntactically valid `OP_REPLY,2` as unusual without counting capture corruption. The corrected regression asserts both paths independently, with the same 504-message threshold. No firmware or firmware control behavior was changed. The simulated two-byte frame being labeled CRC failure by this firmware path is a limitation; these tests do not establish power-loss or hardware behavior.

## Pinned audit

The exact xPack 8.3.1-1.4 Linux x64 archive and multi4in1 board 1.3.1 archive came from the URLs in `takeover/REVIEWER_HANDOFF_USBCTL2.md`. SHA-256 respectively: `31338c3b8bdb32d9082a857f6d65a57c033e7d6eba1662a30c7fb3e83ff46597` and `1b95420a2db6e780329e8090ce50fa1a1c36058d21f0492743d5d32908ffece3`. Both matched before extraction. Python 3.12 with `pyelftools`, `unicorn`, and `pyserial` was used. Command: `PYTHONPATH=/workspace/.deps GCC_BIN=/workspace/pinned/xpack-arm-none-eabi-gcc-8.3.1-1.4/bin BOARD=/workspace/pinned/package_multi_4in1_stm32_board_v1.3.1 sh hopdiag-usb-audit/run_all.sh`. Result: `ALL OFFLINE CHECKS PASSED`, exit 0; full output in `logs/usb-audit-pinned-rerun.log.gz`. The prior run without Python dependencies failed and is retained in `logs/usb-audit-pinned.log.gz`.

This is reproducible offline firmware and reference-hash evidence, not physical hardware readiness. No flashing, serial device or RF operation occurred.

The simulator, original harness test, parser, and SGF22 source blobs are byte-identical at historical `e676804`, authoritative `cedcc1c`, and pre-correction integration `4511abd`. Thus the baseline trace also applies to the untouched authoritative head.

Raw review logs are retained byte-for-byte in gzip files. The HOPDIAG differential suite searches tracked `*.log`, `*.lines`, and `*.raw` for historical capture provenance; plain review logs containing test text polluted that inventory. After compressing them, the focused differential suite passed. The earlier combined failure from this artifact is preserved as `combined-rerun/*.log.gz`.
