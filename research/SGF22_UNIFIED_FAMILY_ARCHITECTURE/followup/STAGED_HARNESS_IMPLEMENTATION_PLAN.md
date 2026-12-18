# Staged Harness Implementation Plan & Honest Time-Estimate Audit

**Claim Audited:** `GENERALIZED_HOPDIAG_DESIGN.md` in `6d7f3812` estimated "~20 minutes per new variant" with a generalized HOPDIAG harness.  
**Verdict:** **Optimistic / Under-Scoped.** Realistic wall-clock time depends sharply on how close the new model is to an already-characterized RF family and whether the receiver exposes RF ACKs.

---

## 1. Three-Stage Implementation Plan

| Stage | Scope & Deliverables | Target Hardware / Codebase | Exit Gate | Estimated Engineering Effort |
|---|---|---|---|---|
| **Stage 1: SGF22-Family Parameterized HOPDIAG** | Refactor `hopdiag/3.4.1/` to separate `hopdiag_engine.h` from `hd_adapter_sgf22.h`; support both F35 (250k Enhanced) and Legacy SGF22 (1M) via `hd_profile_v1`; preserve 100% of `3.4.1` safety interlocks. | Existing STM32 4-in-1 + `hdconsole.py`/`hdlab.py` | Regression-pass on existing F35 logs + dry-run unit tests for all 6 SGF22 subtypes. | **1–2 focused sessions** (~6–10 hrs) |
| **Stage 2: Passive-to-Profile Importer + XN297 Generic Adapter** | Add host-side passive capture analyzer (CRC-8 solver, channel extractor, TREA correlator) emitting `hd_profile_v1` JSON + generic `hd_adapter_xn297.h` + one-way RX servo-tap/operator oracle hook. | Host Python + STM32 XN297 adapter | End-to-end replay on archived T28/J20/CX-10/F35 captures + 1 blind validation test. | **2–4 focused sessions** (~12–20 hrs) |
| **Stage 3: Multi-Chip Adapter Layer (CC2500 / A7105 / CYRF6936)** | Only if future non-XN297 planes justify it: implement additional chip adapters behind `hd_rf_adapter_t`. | MultiProtocol 4-in-1 | 1 non-XN297 reference protocol characterized end-to-end. | **Defer until needed** (do not pre-build) |

---

## 2. Honest Audit of the "~20-Minute per New Variant" Estimate

| Variant Class | Hardware & Safety Setup | Passive Sniff & Frame Decode | Active Traversal & Telemetry Probing | **Realistic Total Bench Time** | Why "~20 min" Was Optimistic |
|---|---|---|---|---|---|
| **Class A: Confirmed SGF22-Family Subtype** (known bind addr, XN297, Enhanced ACK) | 5–10 min (prop removal, power, USB) | 5–10 min | 10–15 min (Stage 1 automated 4-ID probe) | **20–35 min** | Achievable *only* when PHY, bind addr, and ACK observability are already known. |
| **Class B: Unknown XN297-Family Plane** (e.g., P-51D / A160 / new toy plane, possibly one-way RX) | 10–15 min | 15–30 min (bitrate/CRC/channel search) | 20–60 min (one-way RX needs servo/PWM observation, bind retries) | **45–105 min** | One-way RXs break closed-loop RF ACK automation; CRC/switch mapping takes real iteration. |
| **Class C: Non-XN297 or Unknown RF Chip / Custom FHSS** | 15–30 min (SDR + PCB inspection) | 1–4 hrs (demodulation, whitening, framing) | Multi-session | **Hours to Days** | Passive PHY discovery dominates; no harness collapses unknown PHY reverse engineering to 20 min. |
