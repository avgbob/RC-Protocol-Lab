# Evidence inventory

A048 hardware capture under `hopdiag-ng/tests/fixtures/c1_hw_20261219/P51-R2-20261220-105630/captures/`:

- `A048.json`: SHA-256 `3d7407d84f674870cf8af956ecac3bd95e2178c2f1557d8782f4ba9a5faa79da`.
- `A048.lines`: SHA-256 `dcf51036b9f3ebd9a0f08f09b432360c0b51d8565c277b9cf4b3b619af393d54`.

These are stock receiver records replayed into simulated two-receiver scenarios. They are not themselves a simultaneously recorded, independently clocked two-receiver positive control. Further inventory remains open.

Independent packet inspection: among 917 A0 buffers, bytes 0–16 have four distinct values; adding byte 17 yields 77 and extending to byte 23 yields 917. This supports tail variability but does not, alone, prove the protocol-defined payload boundary. A048 metadata marks `quality.verdict=degraded` and `usbdrop_bytes=1170`.
