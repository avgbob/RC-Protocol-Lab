# Operator Quick Start — Multi-Device Bench Capture

**Estimated Essential Bench Time:** ~28 minutes total (6 min setup + 18 min Phases 1–4 + 4 min Phase 5 held-out)  
**Mode:** Strictly receive-only passive capture with existing Sonoff CC2652P + `mpmv2` bench firmware (no firmware changes).

---

## 1. Safety & Prep Checklist (6 min)

- [ ] **REMOVE ALL PROPELLERS** from `RX2`, `RX3`, and `RX4` before connecting any battery.
- [ ] Apply masking-tape labels: `TX1`, `TX2`, `TX3`, `TX4` and `RX1`, `RX2`, `RX3`, `RX4`.
- [ ] Put `TX4` and `RX4` in a **sealed labeled bag** — do **NOT** power them on until the prediction freeze commit is pushed.
- [ ] Tape-mark a fixed bench geometry: Sonoff CC2652P antenna fixed on USB extension, active DUT placed on a marked pad **~30 cm** away (target true-channel RSSI `-28` to `-45 dBm`).
- [ ] Confirm all unused TXs and RXs are **powered OFF / batteries disconnected**.
- [ ] Find your Sonoff serial port (replace `COMx` below with your actual port):
  ```powershell
  python path\to\mpm_bench_capture.py ports
  ```

---

## 2. Dry-Run Verification (30 sec, no hardware needed)

Verify the PowerShell script and paths before touching any aircraft:
```powershell
.\scripts\Run-PhasePreset.ps1 `
  -Phase Phase1_SoloBeacons `
  -Port COMx `
  -CaptureToolPath "path\to\mpm_bench_capture.py" `
  -OutputDir ".\bench_captures" `
  -PropellersRemoved `
  -DryRun
```

---

## 3. Running the Essential Core Phases (Phases 1–4)

Replace `COMx` and `path\to\mpm_bench_capture.py` with your local values.

### Phase 1 — Solo RX Beacons (`RX2`, `RX3`, `RX2` power-cycle) (~4 min)
```powershell
.\scripts\Run-PhasePreset.ps1 -Phase Phase1_SoloBeacons -Port COMx -CaptureToolPath "path\to\mpm_bench_capture.py" -OutputDir ".\bench_captures" -PropellersRemoved
```
*Follow the on-screen prompts: power ON only `RX2`, then only `RX3`, then power-cycle `RX2`.*

### Phase 2 — Solo TX Bind & Restart (`TX2`, `TX3`, `TX2` restart) (~4 min)
```powershell
.\scripts\Run-PhasePreset.ps1 -Phase Phase2_SoloTxBind -Port COMx -CaptureToolPath "path\to\mpm_bench_capture.py" -OutputDir ".\bench_captures" -PropellersRemoved
```

### Phase 3 — Factory Pairs (`TX2+RX2`, `TX3+RX3`) (~5 min)
First run the offline analyzer on Phases 1–2 to confirm each TX's advertised `ch0` and `ch1` (default `52` and `55` if unchanged):
```powershell
python .\tools\multi_device_analyzer.py analyze --manifest ".\bench_captures\capture_manifest.json"
.\scripts\Run-PhasePreset.ps1 -Phase Phase3_FactoryPairs -Port COMx -CaptureToolPath "path\to\mpm_bench_capture.py" -OutputDir ".\bench_captures" -Tx2PrimaryCh 52 -Tx2SecondaryCh 55 -Tx3PrimaryCh 52 -PropellersRemoved
```

### Phase 4 — Minimal Cross-Pair (`TX2 + RX3`) (~3.5 min)
```powershell
.\scripts\Run-PhasePreset.ps1 -Phase Phase4_CrossPair -Port COMx -CaptureToolPath "path\to\mpm_bench_capture.py" -OutputDir ".\bench_captures" -Tx2PrimaryCh 52 -PropellersRemoved
```

### Offline Decision-Tree Check & Prediction Freeze (~3 min, BEFORE opening `TX4`/`RX4`)
```powershell
python .\tools\multi_device_analyzer.py recommend --manifest ".\bench_captures\capture_manifest.json"
python .\tools\multi_device_analyzer.py freeze-predictions --manifest ".\bench_captures\capture_manifest.json" --held-out-tx TX4 --held-out-rx RX4 --out ".\bench_captures\predictions_tx4_rx4.json"
```
Commit `predictions_tx4_rx4.json` (and its SHA-256) **before** opening the `TX4`/`RX4` bag!

### Phase 5 — Strictly Held-Out Validation (`TX4 + RX4`) (~4 min)
```powershell
.\scripts\Run-PhasePreset.ps1 -Phase Phase5_HeldOut -Port COMx -CaptureToolPath "path\to\mpm_bench_capture.py" -OutputDir ".\bench_captures" -HeldOutPredictedCh 52 -PropellersRemoved
python .\tools\multi_device_analyzer.py score-held-out --predictions ".\bench_captures\predictions_tx4_rx4.json" --manifest ".\bench_captures\capture_manifest.json"
```

---

## 4. Reminders
- Never commit raw `.log` files or `.zip` archives to git.
- Keep capture geometry constant; if you bump the dongle or DUT pad, note it via `-GeometryNote`.
- If a capture has `0` packets on an expected bind channel, stop and run `-Phase Conditional_WideBindScan` before proceeding.
