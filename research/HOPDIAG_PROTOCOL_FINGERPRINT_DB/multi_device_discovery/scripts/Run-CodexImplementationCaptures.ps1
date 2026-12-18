<#
.SYNOPSIS
    Minimal automated receive-only capture sequence for Codex KF8XX implementation verification.

.DESCRIPTION
    Runs the ranked high-value passive captures (E6_TX2_RESTART, E7_PAIR_TX2_RX2,
    C1_TRIM_AND_BUTTON_TAIL_MAP, C2_TX3_TIMING_40B_RECHECK, C3_TX_POWEROFF_FAILSAFE_RX_PASSIVE)
    using Invoke-MultiDeviceCapture.ps1 with explicit operator prompts, mandatory safety
    interlocks, and SHA-256 manifest recording. Receive-only; transmits nothing.

.PARAMETER Port
    Serial port of the CC2652P bench dongle (e.g., COMx). Never hardcoded.

.PARAMETER CaptureToolPath
    Path to mpm_bench_capture.py.

.PARAMETER Steps
    Subset of steps to run (default: E6, E7, C1, C2, C3). E10 is intentionally excluded while sealed.

.PARAMETER OutputDir
    Output directory for logs and capture_manifest.json (default: .\codex_captures).

.PARAMETER PropellersRemoved
    Mandatory safety switch confirming propellers are removed or motors disconnected on all aircraft.

.PARAMETER DryRun
    Prints exact commands and prompts without touching the serial port.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateNotNullOrEmpty()]
    [string]$Port,

    [Parameter(Mandatory = $true)]
    [ValidateNotNullOrEmpty()]
    [string]$CaptureToolPath,

    [ValidateSet('E6', 'E7', 'C1', 'C2', 'C3')]
    [string[]]$Steps = @('E6', 'E7', 'C1', 'C2', 'C3'),

    [string]$OutputDir = '.\codex_captures',
    [string]$PythonExe = 'python',
    [switch]$PropellersRemoved,
    [switch]$DryRun
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$driver = Join-Path $PSScriptRoot 'Invoke-MultiDeviceCapture.ps1'
if (-not (Test-Path $driver)) {
    throw "Required capture driver not found: $driver"
}

if (-not $DryRun -and -not $PropellersRemoved) {
    throw 'SAFETY INTERLOCK: Pass -PropellersRemoved after confirming all aircraft propellers are removed or motors disconnected.'
}

function Wait-OperatorPrompt {
    param([string]$Title, [string[]]$Lines)
    Write-Host ''
    Write-Host '============================================================' -ForegroundColor Cyan
    Write-Host "STEP: $Title" -ForegroundColor Cyan
    Write-Host '============================================================' -ForegroundColor Cyan
    foreach ($l in $Lines) { Write-Host "  $l" }
    if (-not $DryRun) {
        Read-Host 'Press ENTER when ready to start receive-only capture'
    }
}

foreach ($step in $Steps) {
    switch ($step) {
        'E6' {
            Wait-OperatorPrompt -Title 'E6_TX2_RESTART (1.0 min) - TX2 ID Persistence & Solo Boot State' -Lines @(
                '1. Confirm ALL aircraft batteries are UNPLUGGED (RX1, RX2, RX3, RX4 all OFF).',
                '2. Place TX2 at 30 cm from the CC2652P dongle.',
                '3. Power TX2 ON for 10 s, then OFF for 5 s, then ON again for 10 s during the 30 s capture.'
            )
            $params = @{
                Port = $Port; CaptureToolPath = $CaptureToolPath; PythonExe = $PythonExe;
                ExperimentId = 'E6_TX2_RESTART'; Phase = 'Codex_P1_E6';
                ActiveTx = 'TX2'; ActiveRx = 'NONE'; PairingContext = 'restart_check';
                Channels = @(@{ Channel = 50; Seconds = 30; NegativeControl = $false });
                OutputDir = $OutputDir; PropellersRemoved = $PropellersRemoved; DryRun = $DryRun
            }
            & $driver @params
        }
        'E7' {
            Wait-OperatorPrompt -Title 'E7_PAIR_TX2_RX2 (2.5 min) - TX2 CH51 Collision & OP_ID=BB6916' -Lines @(
                '1. Confirm ONLY RX2 (Aircraft B, props removed) and TX2 are powered; all other units OFF.',
                '2. Power RX2 ON first, then power TX2 ON and complete normal bind.',
                '3. Hold neutral sticks while CH50, CH51, CH52, and CH54 are swept sequentially (15 s each).'
            )
            $params = @{
                Port = $Port; CaptureToolPath = $CaptureToolPath; PythonExe = $PythonExe;
                ExperimentId = 'E7_PAIR_TX2_RX2'; Phase = 'Codex_P2_E7';
                ActiveTx = 'TX2'; ActiveRx = 'RX2'; PairingContext = 'cross_pair_fresh';
                PriorTxPartner = 'RX1'; PriorRxPartner = 'NONE';
                Channels = @(
                    @{ Channel = 50; Seconds = 15; NegativeControl = $false },
                    @{ Channel = 51; Seconds = 15; NegativeControl = $false },
                    @{ Channel = 52; Seconds = 15; NegativeControl = $false },
                    @{ Channel = 54; Seconds = 15; NegativeControl = $false }
                );
                OutputDir = $OutputDir; PropellersRemoved = $PropellersRemoved; DryRun = $DryRun
            }
            & $driver @params
        }
        'C1' {
            Wait-OperatorPrompt -Title 'C1_TRIM_AND_BUTTON_TAIL_MAP (2.0 min) - pt[9:12] Trim & Mode Mapping' -Lines @(
                '1. Pair TX1 with RX1 (Aircraft A, props removed); all other units OFF.',
                '2. During the 45 s CH52 capture, keep throttle at 0 and press one button per 5 s window:',
                '   0-5 s: Neutral | 5-10 s: Trim Left x3 | 10-15 s: Trim Right x3',
                '   15-20 s: Rate/Mode press #1 | 20-25 s: Press #2 | 25-30 s: Gyro/LED/Other button',
                '   30-45 s: Return to neutral and log exact button names in notes.txt.'
            )
            $params = @{
                Port = $Port; CaptureToolPath = $CaptureToolPath; PythonExe = $PythonExe;
                ExperimentId = 'C1_TRIM_AND_BUTTON_TAIL_MAP'; Phase = 'Codex_P3_C1';
                ActiveTx = 'TX1'; ActiveRx = 'RX1'; PairingContext = 'factory_pair';
                Channels = @(@{ Channel = 52; Seconds = 45; NegativeControl = $false });
                OutputDir = $OutputDir; PropellersRemoved = $PropellersRemoved; DryRun = $DryRun
            }
            & $driver @params
        }
        'C2' {
            Wait-OperatorPrompt -Title 'C2_TX3_TIMING_40B_RECHECK (1.0 min) - TX3 Operational Period (5.00 vs 5.42 ms)' -Lines @(
                '1. Pair TX3 with RX3 (Aircraft C, props removed) at 30 cm; all other units OFF.',
                '2. Hold neutral sticks for 15 s on CH52 using standard 40-byte capture (sync cfcfcfcf).'
            )
            $params = @{
                Port = $Port; CaptureToolPath = $CaptureToolPath; PythonExe = $PythonExe;
                ExperimentId = 'C2_TX3_TIMING_40B_RECHECK'; Phase = 'Codex_P4_C2';
                ActiveTx = 'TX3'; ActiveRx = 'RX3'; PairingContext = 'factory_pair';
                Channels = @(@{ Channel = 52; Seconds = 15; NegativeControl = $false });
                OutputDir = $OutputDir; PropellersRemoved = $PropellersRemoved; DryRun = $DryRun
            }
            & $driver @params
        }
        'C3' {
            Wait-OperatorPrompt -Title 'C3_TX_POWEROFF_FAILSAFE_RX_PASSIVE (1.5 min) - Aircraft Link-Loss Recovery' -Lines @(
                '1. Start with TX1 paired and operating with RX1 (Aircraft A, props removed).',
                '2. At t = 5 s into the 25 s CH51 capture, switch TX1 OFF while leaving RX1 powered ON.',
                '3. Capture records exact delay until RX1 resumes CH51 bind beacons (if any).'
            )
            $params = @{
                Port = $Port; CaptureToolPath = $CaptureToolPath; PythonExe = $PythonExe;
                ExperimentId = 'C3_TX_POWEROFF_FAILSAFE_RX_PASSIVE'; Phase = 'Codex_P5_C3';
                ActiveTx = 'TX1'; ActiveRx = 'RX1'; PairingContext = 'factory_pair';
                Channels = @(@{ Channel = 51; Seconds = 25; NegativeControl = $false });
                OutputDir = $OutputDir; PropellersRemoved = $PropellersRemoved; DryRun = $DryRun
            }
            & $driver @params
        }
    }
}

Write-Host ''
Write-Host "Completed requested Codex capture steps: $($Steps -join ', ')" -ForegroundColor Green
