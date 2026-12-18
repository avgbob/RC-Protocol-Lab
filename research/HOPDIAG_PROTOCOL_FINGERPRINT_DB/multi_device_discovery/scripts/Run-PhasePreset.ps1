<#
.SYNOPSIS
    Phase-level passive capture presets matching MINIMUM_CAPTURE_SEQUENCE.md.

.DESCRIPTION
    Guides the operator through each essential, conditional, or held-out phase with
    explicit device power-state prompts and invokes Invoke-MultiDeviceCapture.ps1.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet(
        "Phase1_SoloBeacons",
        "Phase2_SoloTxBind",
        "Phase3_FactoryPairs",
        "Phase4_CrossPair",
        "Phase5_HeldOut",
        "Conditional_WideBindScan",
        "Conditional_RebindRepeat",
        "Conditional_SecondCrossPair",
        "Conditional_RetainedStartup"
    )]
    [string]$Phase,

    [Parameter(Mandatory = $true)]
    [ValidateNotNullOrEmpty()]
    [string]$Port,

    [Parameter(Mandatory = $true)]
    [ValidateNotNullOrEmpty()]
    [string]$CaptureToolPath,

    [string]$OutputDir = ".\bench_captures",
    [string]$PythonExe = "python",
    [int]$Baud = 921600,
    [int]$Tx2PrimaryCh = 52,
    [int]$Tx2SecondaryCh = 55,
    [int]$Tx3PrimaryCh = 52,
    [int]$HeldOutPredictedCh = 52,
    [string]$WideScanDevice = "RX2",
    [ValidateSet("transmitter", "receiver")]
    [string]$WideScanRole = "receiver",
    [string]$GeometryNote = "bench_jig_30cm_fixed",
    [switch]$PropellersRemoved,
    [switch]$NoPrompt,
    [switch]$DryRun
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$driver = Join-Path -Path $PSScriptRoot -ChildPath "Invoke-MultiDeviceCapture.ps1"
if (-not (Test-Path -LiteralPath $driver)) {
    throw "Driver script not found at '$driver'."
}

function Prompt-BenchState {
    param([string]$Message)
    Write-Host ""
    Write-Host "=== BENCH STATE ===" -ForegroundColor Magenta
    Write-Host $Message -ForegroundColor White
    if (-not $DryRun -and -not $NoPrompt) {
        [void](Read-Host "Press Enter when ready to capture")
    }
}

$common = @{
    Port            = $Port
    CaptureToolPath = $CaptureToolPath
    OutputDir       = $OutputDir
    PythonExe       = $PythonExe
    Baud            = $Baud
    GeometryNote    = $GeometryNote
}
if ($PropellersRemoved) { $common["PropellersRemoved"] = $true }
if ($DryRun) { $common["DryRun"] = $true }

switch ($Phase) {
    "Phase1_SoloBeacons" {
        Prompt-BenchState "Power ON ONLY RX2 (props removed; all TXs and other RXs OFF). Place RX2 on marked bench pad."
        & $driver @common -ExperimentId "E1_RX2_SOLO" -Phase "Phase1_SoloBeacons" -ActiveTx "NONE" -ActiveRx "RX2" -PairingContext "solo_rx" -Channels @(
            @{ Channel = 51; Seconds = 15; NegativeControl = $false },
            @{ Channel = 50; Seconds = 10; NegativeControl = $false },
            @{ Channel = 49; Seconds = 8;  NegativeControl = $true  },
            @{ Channel = 52; Seconds = 10; NegativeControl = $false }
        )

        Prompt-BenchState "Power OFF RX2. Power ON ONLY RX3 (props removed; all TXs OFF). Place RX3 on marked bench pad."
        & $driver @common -ExperimentId "E2_RX3_SOLO" -Phase "Phase1_SoloBeacons" -ActiveTx "NONE" -ActiveRx "RX3" -PairingContext "solo_rx" -Channels @(
            @{ Channel = 51; Seconds = 15; NegativeControl = $false },
            @{ Channel = 50; Seconds = 10; NegativeControl = $false },
            @{ Channel = 49; Seconds = 8;  NegativeControl = $true  }
        )

        Prompt-BenchState "Power OFF RX3. Power-cycle RX2 ON (second fresh boot, props removed; all TXs OFF)."
        & $driver @common -ExperimentId "E3_RX2_POWERCYCLE" -Phase "Phase1_SoloBeacons" -ActiveTx "NONE" -ActiveRx "RX2" -PairingContext "restart_check" -Channels @(
            @{ Channel = 51; Seconds = 10; NegativeControl = $false }
        )
    }

    "Phase2_SoloTxBind" {
        Prompt-BenchState "Ensure ALL aircraft RXs are OFF. Power ON ONLY TX2 (sticks neutral) on marked bench pad."
        & $driver @common -ExperimentId "E4_TX2_SOLO" -Phase "Phase2_SoloTxBind" -ActiveTx "TX2" -ActiveRx "NONE" -PairingContext "solo_tx" -Channels @(
            @{ Channel = 50; Seconds = 15; NegativeControl = $false },
            @{ Channel = 49; Seconds = 8;  NegativeControl = $true  },
            @{ Channel = 52; Seconds = 10; NegativeControl = $false }
        )

        Prompt-BenchState "Power OFF TX2. Power ON ONLY TX3 (sticks neutral; all RXs OFF)."
        & $driver @common -ExperimentId "E5_TX3_SOLO" -Phase "Phase2_SoloTxBind" -ActiveTx "TX3" -ActiveRx "NONE" -PairingContext "solo_tx" -Channels @(
            @{ Channel = 50; Seconds = 15; NegativeControl = $false },
            @{ Channel = 49; Seconds = 8;  NegativeControl = $true  }
        )

        Prompt-BenchState "Power OFF TX3. Power-cycle TX2 ON (second fresh boot; sticks neutral; all RXs OFF)."
        & $driver @common -ExperimentId "E6_TX2_RESTART" -Phase "Phase2_SoloTxBind" -ActiveTx "TX2" -ActiveRx "NONE" -PairingContext "restart_check" -Channels @(
            @{ Channel = 50; Seconds = 10; NegativeControl = $false }
        )
    }

    "Phase3_FactoryPairs" {
        Prompt-BenchState "Power ON RX2 (props removed), then power ON TX2 immediately after pressing Enter (factory pair TX2+RX2)."
        & $driver @common -ExperimentId "E7_PAIR_TX2_RX2" -Phase "Phase3_FactoryPairs" -ActiveTx "TX2" -ActiveRx "RX2" -PairingContext "factory_pair" -Channels @(
            @{ Channel = 50;              Seconds = 15; NegativeControl = $false },
            @{ Channel = $Tx2PrimaryCh;   Seconds = 20; NegativeControl = $false },
            @{ Channel = 49;              Seconds = 8;  NegativeControl = $true  },
            @{ Channel = $Tx2SecondaryCh; Seconds = 10; NegativeControl = $false }
        )

        Prompt-BenchState "Power OFF TX2 and RX2. Power ON RX3 (props removed), then power ON TX3 immediately after pressing Enter (factory pair TX3+RX3)."
        & $driver @common -ExperimentId "E8_PAIR_TX3_RX3" -Phase "Phase3_FactoryPairs" -ActiveTx "TX3" -ActiveRx "RX3" -PairingContext "factory_pair" -Channels @(
            @{ Channel = 50;            Seconds = 15; NegativeControl = $false },
            @{ Channel = $Tx3PrimaryCh; Seconds = 20; NegativeControl = $false },
            @{ Channel = 49;            Seconds = 8;  NegativeControl = $true  }
        )
    }

    "Phase4_CrossPair" {
        Prompt-BenchState "Ensure TX3 and RX2 are OFF. Power ON RX3 (props removed), then power ON TX2 immediately after pressing Enter (cross-pair TX2+RX3)."
        & $driver @common -ExperimentId "E9_CROSSPAIR_TX2_RX3" -Phase "Phase4_CrossPair" -ActiveTx "TX2" -ActiveRx "RX3" -PairingContext "cross_pair_fresh" -PriorTxPartner "RX2" -PriorRxPartner "TX3" -Channels @(
            @{ Channel = 50;            Seconds = 15; NegativeControl = $false },
            @{ Channel = $Tx2PrimaryCh; Seconds = 20; NegativeControl = $false },
            @{ Channel = 49;            Seconds = 8;  NegativeControl = $true  }
        )
    }

    "Phase5_HeldOut" {
        Prompt-BenchState "VERIFY predictions_tx4_rx4.json IS COMMITTED WITH SHA-256! Unseal TX4/RX4 (remove RX4 props). Power ON ONLY RX4."
        & $driver @common -ExperimentId "E10_HELDOUT_RX4_SOLO" -Phase "Phase5_HeldOut" -ActiveTx "NONE" -ActiveRx "RX4" -PairingContext "held_out" -Channels @(
            @{ Channel = 51; Seconds = 12; NegativeControl = $false },
            @{ Channel = 49; Seconds = 6;  NegativeControl = $true  }
        )

        Prompt-BenchState "Power OFF RX4. Power ON ONLY TX4 (sticks neutral)."
        & $driver @common -ExperimentId "E10_HELDOUT_TX4_SOLO" -Phase "Phase5_HeldOut" -ActiveTx "TX4" -ActiveRx "NONE" -PairingContext "held_out" -Channels @(
            @{ Channel = 50; Seconds = 12; NegativeControl = $false }
        )

        Prompt-BenchState "Power ON RX4 (props removed), then power ON TX4 immediately after pressing Enter (held-out pair TX4+RX4)."
        & $driver @common -ExperimentId "E10_HELDOUT_PAIR_TX4_RX4" -Phase "Phase5_HeldOut" -ActiveTx "TX4" -ActiveRx "RX4" -PairingContext "held_out" -Channels @(
            @{ Channel = 50;                  Seconds = 12; NegativeControl = $false },
            @{ Channel = $HeldOutPredictedCh; Seconds = 20; NegativeControl = $false },
            @{ Channel = 49;                  Seconds = 6;  NegativeControl = $true  }
        )
    }

    "Conditional_WideBindScan" {
        $txLbl = if ($WideScanRole -eq "transmitter") { $WideScanDevice } else { "NONE" }
        $rxLbl = if ($WideScanRole -eq "receiver")    { $WideScanDevice } else { "NONE" }
        Prompt-BenchState "Conditional C1: Power ON ONLY $WideScanDevice ($WideScanRole). Sweeping CH45..CH56 (8s each)."
        $chs = 45..56 | ForEach-Object { @{ Channel = $_; Seconds = 8; NegativeControl = $false } }
        & $driver @common -ExperimentId ("C1_WIDE_BIND_SCAN_" + $WideScanDevice) -Phase "Conditional_WideBindScan" -ActiveTx $txLbl -ActiveRx $rxLbl -PairingContext "conditional_scan" -Channels $chs
    }

    "Conditional_RebindRepeat" {
        Prompt-BenchState "Conditional C2: Power-cycle both RX3 (props removed) and TX2 for a fresh repeat cross-pair."
        & $driver @common -ExperimentId "C2_REBIND_REPEAT" -Phase "Conditional_RebindRepeat" -ActiveTx "TX2" -ActiveRx "RX3" -PairingContext "cross_pair_repeat" -Channels @(
            @{ Channel = 50;            Seconds = 15; NegativeControl = $false },
            @{ Channel = $Tx2PrimaryCh; Seconds = 15; NegativeControl = $false }
        )
    }

    "Conditional_SecondCrossPair" {
        Prompt-BenchState "Conditional C3: Ensure TX2 and RX3 are OFF. Power ON RX2 (props removed), then TX3 (reciprocal cross-pair TX3+RX2)."
        & $driver @common -ExperimentId "C3_SECOND_CROSSPAIR_TX3_RX2" -Phase "Conditional_SecondCrossPair" -ActiveTx "TX3" -ActiveRx "RX2" -PairingContext "cross_pair_fresh" -PriorTxPartner "RX3" -PriorRxPartner "TX2" -Channels @(
            @{ Channel = 50;            Seconds = 15; NegativeControl = $false },
            @{ Channel = $Tx3PrimaryCh; Seconds = 20; NegativeControl = $false },
            @{ Channel = 49;            Seconds = 8;  NegativeControl = $true  }
        )
    }

    "Conditional_RetainedStartup" {
        Prompt-BenchState "Conditional C4: Power ON previously paired TX2 SOLO (RX2 OFF)."
        & $driver @common -ExperimentId "C4_RETAINED_TX2_SOLO" -Phase "Conditional_RetainedStartup" -ActiveTx "TX2" -ActiveRx "NONE" -PairingContext "retained_startup" -Channels @(
            @{ Channel = 50;            Seconds = 25; NegativeControl = $false },
            @{ Channel = $Tx2PrimaryCh; Seconds = 25; NegativeControl = $false }
        )
        Prompt-BenchState "Conditional C4: Power OFF TX2. Power ON previously paired RX2 SOLO (props removed)."
        & $driver @common -ExperimentId "C4_RETAINED_RX2_SOLO" -Phase "Conditional_RetainedStartup" -ActiveTx "NONE" -ActiveRx "RX2" -PairingContext "retained_startup" -Channels @(
            @{ Channel = 51; Seconds = 25; NegativeControl = $false }
        )
    }
}
