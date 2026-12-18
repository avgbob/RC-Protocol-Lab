<#
.SYNOPSIS
    Passive RF capture driver for multi-device HOPDIAG discovery using mpm_bench_capture.py.

.DESCRIPTION
    Executes receive-only CC2652P mpmv2 bench captures (preset nrf250k, sync cfcfcfcf, rxraw 40 75)
    across one or more channels, records device/pairing/geometry metadata into capture_manifest.json,
    and computes SHA-256 hashes for every captured log file.

    Compatible with mpm_bench_capture.py CLI:
      python mpm_bench_capture.py -p <Port> -b <Baud> --log <File> exec <cmds...> --listen <Sec>

.PARAMETER Port
    Serial port of the Sonoff CC2652P dongle (e.g., COMx, or mpm/cc/v2). Never hardcoded.

.PARAMETER CaptureToolPath
    Path to mpm_bench_capture.py.

.PARAMETER ExperimentId
    Campaign experiment identifier (e.g., E1_RX2_SOLO, E9_CROSSPAIR_TX2_RX3).

.PARAMETER Phase
    Phase folder name (e.g., Phase1_SoloBeacons).

.PARAMETER ActiveTx
    Active transmitter label (e.g., TX2) or NONE.

.PARAMETER ActiveRx
    Active receiver label (e.g., RX2) or NONE.

.PARAMETER PairingContext
    Pairing context tag (solo_rx, solo_tx, restart_check, factory_pair, cross_pair_fresh, held_out, custom).

.PARAMETER Channels
    Array of hashtables specifying channel sweeps: @{ Channel = 51; Seconds = 15; NegativeControl = $false }.

.PARAMETER OutputDir
    Directory where phase folders, logs, and capture_manifest.json are written.

.PARAMETER PropellersRemoved
    Required safety confirmation switch for any live capture involving an aircraft receiver.

.PARAMETER DryRun
    Prints exact mpm_bench_capture.py commands without opening the serial port or writing logs.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateNotNullOrEmpty()]
    [string]$Port,

    [Parameter(Mandatory = $true)]
    [ValidateNotNullOrEmpty()]
    [string]$CaptureToolPath,

    [Parameter(Mandatory = $true)]
    [ValidateNotNullOrEmpty()]
    [string]$ExperimentId,

    [Parameter(Mandatory = $true)]
    [ValidateNotNullOrEmpty()]
    [string]$Phase,

    [string]$ActiveTx = "NONE",
    [string]$ActiveRx = "NONE",
    [string]$PairingContext = "custom",
    [string]$PriorTxPartner = "",
    [string]$PriorRxPartner = "",

    [Parameter(Mandatory = $true)]
    [hashtable[]]$Channels,

    [string]$OutputDir = ".\bench_captures",
    [string]$PythonExe = "python",
    [int]$Baud = 921600,
    [string]$Preset = "nrf250k",
    [string]$SyncWord = "cfcfcfcf",
    [string]$RxRawArgs = "40 75",
    [string]$GeometryNote = "bench_jig_30cm_fixed",
    [switch]$PropellersRemoved,
    [switch]$DryRun
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

if (-not $DryRun) {
    if ($ActiveRx -ne "NONE" -and -not $PropellersRemoved) {
        throw "SAFETY STOP: -PropellersRemoved must be specified before running live captures with an active aircraft ($ActiveRx)."
    }
    if (-not (Test-Path -LiteralPath $CaptureToolPath)) {
        throw "mpm_bench_capture.py not found at '$CaptureToolPath'. Pass -CaptureToolPath with the valid script location."
    }
}

$phaseDir = Join-Path -Path $OutputDir -ChildPath $Phase
$manifestPath = Join-Path -Path $OutputDir -ChildPath "capture_manifest.json"

if (-not $DryRun) {
    New-Item -ItemType Directory -Path $phaseDir -Force | Out-Null
}

function Load-OrInitManifest {
    param([string]$Path)
    if (Test-Path -LiteralPath $Path) {
        $raw = Get-Content -LiteralPath $Path -Raw -Encoding UTF8
        return ($raw | ConvertFrom-Json)
    }
    return [pscustomobject]@{
        schema_version = "1.0.0"
        instrument     = [pscustomobject]@{
            hardware  = "Sonoff_CC2652P"
            firmware  = "mpmv2_bench"
            mode      = "receive_only"
            preset    = $Preset
            sync_cmd  = $SyncWord
            rxraw_cmd = "rxraw $RxRawArgs"
        }
        captures       = @()
    }
}

$manifest = if (-not $DryRun) { Load-OrInitManifest -Path $manifestPath } else { $null }
$records = New-Object System.Collections.ArrayList

$stepIdx = 0
foreach ($entry in $Channels) {
    $stepIdx++
    $ch = [int]$entry.Channel
    $sec = [int]$entry.Seconds
    $isNegCtrl = $false
    if ($entry.ContainsKey("NegativeControl")) {
        $isNegCtrl = [bool]$entry.NegativeControl
    }

    $tag = if ($isNegCtrl) { "NEGCTRL" } else { "RF" }
    $captureId = "{0}_{1:D2}_CH{2:D2}_{3}" -f $ExperimentId, $stepIdx, $ch, $tag
    $logName = "$captureId.log"
    $logFullPath = Join-Path -Path $phaseDir -ChildPath $logName
    $relLogPath = "$Phase/$logName"

    $argsList = @(
        $CaptureToolPath,
        "-p", $Port,
        "-b", "$Baud",
        "--log", $logFullPath,
        "exec",
        "stop",
        "preset $Preset",
        "ch $ch",
        "sync $SyncWord",
        "rxraw $RxRawArgs",
        "--listen", "$sec"
    )

    Write-Host ("[{0}] CH{1:D2} ({2}s, {3}) TX={4} RX={5}" -f $ExperimentId, $ch, $sec, $tag, $ActiveTx, $ActiveRx) -ForegroundColor Cyan

    if ($DryRun) {
        $quoted = ($argsList | ForEach-Object { if ($_ -match '\s') { '"' + $_ + '"' } else { $_ } }) -join " "
        Write-Host "  DRY-RUN: $PythonExe $quoted" -ForegroundColor Yellow
        continue
    }

    $utcStart = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    & $PythonExe @argsList
    $exitCode = $LASTEXITCODE
    if ($exitCode -ne 0) {
        throw "mpm_bench_capture.py exited with code $exitCode on $captureId."
    }

    $actualPath = $logFullPath
    if (-not (Test-Path -LiteralPath $actualPath)) {
        throw "Expected capture log not found at '$actualPath'."
    }
    $sha256 = (Get-FileHash -LiteralPath $actualPath -Algorithm SHA256).Hash.ToLowerInvariant()

    $rec = [pscustomobject]@{
        capture_id                   = $captureId
        experiment_id                = $ExperimentId
        phase                        = $Phase
        utc_started                  = $utcStart
        active_tx                    = $ActiveTx
        active_rx                    = $ActiveRx
        pairing_context              = $PairingContext
        prior_tx_partner             = $PriorTxPartner
        prior_rx_partner             = $PriorRxPartner
        channel                      = $ch
        is_negative_control          = $isNegCtrl
        duration_s                   = $sec
        geometry_tag                 = $GeometryNote
        propellers_removed_confirmed = [bool]$PropellersRemoved
        log_path                     = $relLogPath
        log_sha256                   = $sha256
    }
    [void]$records.Add($rec)
}

if (-not $DryRun) {
    $stopLog = Join-Path -Path $phaseDir -ChildPath ($ExperimentId + "_STOP.log")
    & $PythonExe $CaptureToolPath -p $Port -b "$Baud" --log $stopLog exec "stop"
    if ($LASTEXITCODE -ne 0) {
        Write-Warning "Final stop command returned exit code $LASTEXITCODE."
    }

    $existing = @($manifest.captures)
    $manifest.captures = $existing + @($records)
    $jsonOut = $manifest | ConvertTo-Json -Depth 6
    Set-Content -LiteralPath $manifestPath -Value $jsonOut -Encoding UTF8
    Write-Host "Updated manifest: $manifestPath ($($records.Count) new capture(s))" -ForegroundColor Green
}
