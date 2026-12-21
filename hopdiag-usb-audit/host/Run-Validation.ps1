# P51 consolidated hardware validation: the single entry point (Windows PowerShell 5.1 or 7).
#
#   .\Run-Validation.ps1 -SelfTest                 offline rehearsal of both stages against the protocol model
#   .\Run-Validation.ps1 -Stage USBCTL1 -Port COM4  after flashing the USBCTL1 image
#   .\Run-Validation.ps1 -Stage TFIX1   -Port COM4  after flashing the TFIX1 image
#
# Both stages write into the same .\validation folder; the last run leaves .\validation\P51-validation-evidence.zip,
# the single file to return. Uses the bundled pyserial: no pip install. Procedure: HARDWARE_VALIDATION_PLAN.md.
param(
    [ValidateSet("USBCTL1", "TFIX1")][string]$Stage,
    [string]$Port = "",
    [switch]$SelfTest,
    [string]$Out = ".\validation"
)
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$images = @{
    "USBCTL1" = @{ File = "P51_R2_USBCTL2_BENCH_ONLY_HW_UNVALIDATED_AETR.bin"; Sha = "5a45c491a0625758fe6d90bb1d2376467b9f3ccd165b13ab07f3c938686066e2"; Bytes = 67916 }   # stage USBCTL1 runs the USBCTL2 image
    "TFIX1"   = @{ File = "P51_R2_TFIX1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin";   Sha = "b3be0d3549e1cc2467e16f4c4c9e8a101b8d378d749ebb320289f8f16557f26b"; Bytes = 63076 }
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
    exit $LASTEXITCODE
}
if (-not $Stage) { Write-Host "Give -Stage USBCTL1 or -Stage TFIX1 (or -SelfTest)." -ForegroundColor Red; exit 2 }
if ($Port -notmatch '^COM\d{1,3}$') { Write-Host "Give -Port COMn (Device Manager > Ports)." -ForegroundColor Red; exit 2 }

# The image you flashed must be exactly this one.
$img = $images[$Stage]
$path = @((Join-Path $here "images\$($img.File)"), (Join-Path $here "..\fw\images\ctl-on-c2\$($img.File)"),
          (Join-Path $here "..\fw\images\tfix\$($img.File)")) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $path) { Write-Host "Image $($img.File) not found next to this script." -ForegroundColor Red; exit 2 }
$sha = (Get-FileHash $path -Algorithm SHA256).Hash.ToLower()
$len = (Get-Item $path).Length
Write-Host "Image  $path"
Write-Host "SHA256 $sha  ($len bytes)"
if ($sha -ne $img.Sha -or $len -ne $img.Bytes) { Write-Host "HASH OR SIZE MISMATCH: do not flash this file." -ForegroundColor Red; exit 3 }
Write-Host "Hash and size match. This file must be the one flashed to the module." -ForegroundColor Green
$ans = Read-Host "Has exactly this image been flashed, and is the radio on MULTI SGF22 F35, AETR, RX 00, Option 2? Type YES"
if ($ans -ne "YES") { Write-Host "Stopped before opening $Port." ; exit 4 }

& $python @pyArgs $tool --port $Port --stage $Stage.ToLower() --image $path --out $Out
$code = $LASTEXITCODE
$zip = Join-Path $Out "P51-validation-evidence.zip"
if (Test-Path $zip) {
    Write-Host ""
    Write-Host "Evidence package: $((Resolve-Path $zip).Path)"
    Write-Host "SHA256 $((Get-FileHash $zip -Algorithm SHA256).Hash.ToLower())"
}
if ($code -eq 0) { Write-Host "STAGE $Stage PASSED" -ForegroundColor Green } else { Write-Host "STAGE ${Stage}: one or more checks FAILED or aborted (see the result JSON)" -ForegroundColor Yellow }
exit $code
