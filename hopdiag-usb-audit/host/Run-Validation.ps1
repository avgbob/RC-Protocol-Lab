# P51 consolidated hardware validation: the single entry point (Windows PowerShell 5.1 or 7).
#
#   .\Run-Validation.ps1 -SelfTest                 offline rehearsal of both stages against the protocol model
#   .\Run-Validation.ps1 -Stage USBCTL1 -Port COM4  after flashing the USBCTL1 image
#   .\Run-Validation.ps1 -Stage TFIX1   -Port COM4  after flashing the TFIX1 image
#   .\Run-Validation.ps1 -Stage TI-USBCTL2-LOAD -Port COM4 -AcceptedReview <verdict.md>   GATED: only after a separate
#                                                  reviewer accepted USBCTL2; sends HELLO + STATUS (read-only)
#   .\Run-Validation.ps1 -Stage TI-R2 | TI-TFIX1 | TI-USBCTL2 -Port COM4   instrumented timing builds (measurement only;
#                                                  passive, nothing is sent to the module; see TIMING_INSTRUMENTATION.md)
#
# Both stages write into the same .\validation folder; the last run leaves .\validation\P51-validation-evidence.zip,
# the single file to return. Uses the bundled pyserial: no pip install. Procedure: HARDWARE_VALIDATION_PLAN.md.
param(
    [ValidateSet("USBCTL1", "TFIX1", "TI-R2", "TI-TFIX1", "TI-USBCTL2", "TI-USBCTL2-LOAD", "C3X", "TI-C3X", "TI-C3X-LOAD")][string]$Stage,
    [string]$AcceptedReview = "",
    [string]$Port = "",
    [switch]$SelfTest,
    [string]$Out = ".\validation"
)
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$images = @{
    "USBCTL1" = @{ File = "P51_R2_USBCTL2_BENCH_ONLY_HW_UNVALIDATED_AETR.bin"; Sha = "5a45c491a0625758fe6d90bb1d2376467b9f3ccd165b13ab07f3c938686066e2"; Bytes = 67916 }   # stage USBCTL1 runs the USBCTL2 image
    "TFIX1"   = @{ File = "P51_R2_TFIX1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin";   Sha = "b3be0d3549e1cc2467e16f4c4c9e8a101b8d378d749ebb320289f8f16557f26b"; Bytes = 63076 }
    "TI-R2"      = @{ File = "P51_R2_TI1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin";         Sha = "20f286c9062d6b46bb418aa3704d5b833d6866f4074c8b5e5f1aad7a52fe80f9"; Bytes = 63708 }
    "TI-TFIX1"   = @{ File = "P51_R2_TFIX1_TI1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin";   Sha = "7a81a75e2d597a916eba26e99acbf7fb8b2278d01cf67e9c56dc03d3ff26c7d0"; Bytes = 63708 }
    "TI-USBCTL2" = @{ File = "P51_R2_USBCTL2_TI1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin"; Sha = "3ab1641f99bcbfee22146f7d73ec077ef14c0c9793fdbeb208f9d63a93fa0fdd"; Bytes = 68564 }
    "C3X"        = @{ File = "P51_R2_USBCTL3X_EXPERIMENTAL_HW_UNVALIDATED_AETR.bin";     Sha = "84c3d567d5f2d65d088265ed045e1ee43cff72261e61a378a21ba8dcd468b55d"; Bytes = 68524 }   # gated: -AcceptedReview
    "TI-C3X"     = @{ File = "P51_R2_USBCTL3X_TI1_EXPERIMENTAL_HW_UNVALIDATED_AETR.bin"; Sha = "3ac65b877eb4aedf0d34a6434e7aabbbc7d7518329246aa8b528fcac67083348"; Bytes = 69148 }   # gated
    "TI-C3X-LOAD" = @{ File = "P51_R2_USBCTL3X_TI1_EXPERIMENTAL_HW_UNVALIDATED_AETR.bin"; Sha = "3ac65b877eb4aedf0d34a6434e7aabbbc7d7518329246aa8b528fcac67083348"; Bytes = 69148 }   # gated
    "TI-USBCTL2-LOAD" = @{ File = "P51_R2_USBCTL2_TI1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin"; Sha = "3ab1641f99bcbfee22146f7d73ec077ef14c0c9793fdbeb208f9d63a93fa0fdd"; Bytes = 68564 }   # gated: -AcceptedReview
}

# Python 3: the py launcher first, then python on PATH.
$python = $null; $pyArgs = @()
if (Get-Command py -ErrorAction SilentlyContinue) { $python = "py"; $pyArgs = @("-3") }
elseif (Get-Command python -ErrorAction SilentlyContinue) { $python = "python" }
if (-not $python) { Write-Host "Python 3 is required (python.org). Install it, then run this again." -ForegroundColor Red; exit 2 }
& $python @pyArgs -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)"
if ($LASTEXITCODE -ne 0) { Write-Host "Python 3.8 or newer is required." -ForegroundColor Red; exit 2 }

$tool = Join-Path $here "host\p51_validation.py"
if (-not (Test-Path $tool)) { $tool = Join-Path $here "p51_validation.py" }   # repository layout: same folder

if ($SelfTest) {
    & $python @pyArgs $tool --selftest --stage all --out "$Out-selftest"
    $c1 = $LASTEXITCODE
    & $python @pyArgs $tool --selftest --stage timing-all --out "$Out-selftest-timing"
    if ($c1 -ne 0) { exit $c1 }
    exit $LASTEXITCODE
}
if (-not $Stage) { Write-Host "Give -Stage USBCTL1, TFIX1, TI-R2, TI-TFIX1 or TI-USBCTL2 (or -SelfTest)." -ForegroundColor Red; exit 2 }
if ($Port -notmatch '^COM\d{1,3}$') { Write-Host "Give -Port COMn (Device Manager > Ports)." -ForegroundColor Red; exit 2 }

# The image you flashed must be exactly this one.
$img = $images[$Stage]
$path = @((Join-Path $here "images\$($img.File)"), (Join-Path $here "images\c3x\$($img.File)"), (Join-Path $here "..\fw\images\ctl-on-c2\$($img.File)"),
          (Join-Path $here "..\fw\images\tfix\$($img.File)"), (Join-Path $here "..\fw\images\timing\r2-ti\$($img.File)"),
          (Join-Path $here "..\fw\images\timing\tfix-ti\$($img.File)"),
          (Join-Path $here "..\fw\images\timing\ctl-ti\$($img.File)"),
          (Join-Path $here "..\fw\images\experimental\ctl3x-r5\$($img.File)"),
          (Join-Path $here "..\fw\images\experimental\ctl3x-r5-ti\$($img.File)")) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $path) { Write-Host "Image $($img.File) not found next to this script." -ForegroundColor Red; exit 2 }
$sha = (Get-FileHash $path -Algorithm SHA256).Hash.ToLower()
$len = (Get-Item $path).Length
Write-Host "Image  $path"
Write-Host "SHA256 $sha  ($len bytes)"
if ($sha -ne $img.Sha -or $len -ne $img.Bytes) { Write-Host "HASH OR SIZE MISMATCH: do not flash this file." -ForegroundColor Red; exit 3 }
Write-Host "Hash and size match. This file must be the one flashed to the module." -ForegroundColor Green
$ans = Read-Host "Has exactly this image been flashed, and is the radio on MULTI SGF22 F35, AETR, RX 00, Option 2? Type YES"
if ($ans -ne "YES") { Write-Host "Stopped before opening $Port." ; exit 4 }

$extra = @(); if ($AcceptedReview) { $extra = @("--accepted-review", $AcceptedReview) }
& $python @pyArgs $tool --port $Port --stage $Stage.ToLower() --image $path --out $Out @extra
$code = $LASTEXITCODE
$zip = Join-Path $Out "P51-validation-evidence.zip"
if (Test-Path $zip) {
    Write-Host ""
    Write-Host "Evidence package: $((Resolve-Path $zip).Path)"
    Write-Host "SHA256 $((Get-FileHash $zip -Algorithm SHA256).Hash.ToLower())"
}
if ($code -eq 0) { Write-Host "STAGE $Stage PASSED" -ForegroundColor Green } else { Write-Host "STAGE ${Stage}: one or more checks FAILED or aborted (see the result JSON)" -ForegroundColor Yellow }
exit $code
