# Synthetic validation checkpoint

`python3 hopdiag-ng/host/tests/test_alignment.py` passes seven deterministic tests: fixed offset without drift claim, repeated-payload ambiguity, packet loss, insufficient unique anchors, inconsistent offsets, no overlap and malformed timestamps. These cases are unit-level evidence only. The full acceptance matrix in the assignment remains open.

Adversarial additions: repeated packet aliases can override a low-residual unique-anchor fit, and a short observation window never claims 30-second validity or a drift estimate. Nine engine tests pass. Further clock-wrap, piecewise, outlier and quantization cases are still pending.
