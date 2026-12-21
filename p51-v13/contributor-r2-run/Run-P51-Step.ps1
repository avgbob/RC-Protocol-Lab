# One P51 experiment step: record with the R2 recorder (checks the R2 image hash), then print the decision summary.
#   powershell -ExecutionPolicy Bypass -File .\Run-P51-Step.ps1 -Step D1 -Rx 8 -Port COM4 [-Seconds 90]
# Bench only. Propeller off, aircraft restrained, throttle minimum. The recorder only reads USB; it sends nothing.
param([Parameter(Mandatory=$true)][string]$Step,
      [Parameter(Mandatory=$true)][ValidateRange(0,9)][int]$Rx,
      [string]$Port = "COM4",
      [int]$Seconds = 90)
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$rec  = Join-Path $here "..\consolidated-build-r2\bench_recorder.py"
$out  = Join-Path $here ("captures\{0}-RX{1:D2}-{2}" -f $Step, $Rx, (Get-Date -Format "yyyyMMdd-HHmmss"))
New-Item -ItemType Directory -Force -Path (Split-Path $out) | Out-Null
Write-Host "Step $Step  RX $Rx  port $Port  $Seconds s  ->  $out"
Write-Host "Set the Q X7 model to RX $Rx, Option 0 BEFORE pressing Enter. Follow the step's physical actions while recording."
Read-Host "Press Enter to start recording" | Out-Null
py -3 $rec --port $Port --rx $Rx --seconds $Seconds --out $out
py -3 (Join-Path $here "p51_decide.py") $out
Write-Host ""
Write-Host "Write down what the aircraft did (LED, surfaces, motor), then keep the whole folder: $out"
