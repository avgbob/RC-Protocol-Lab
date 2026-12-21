# P51 USB-control host tool launcher for Windows PowerShell.
#   .\Run-P51CTL.ps1 -Port COM5 -Action probe
#   .\Run-P51CTL.ps1 -Port COM5 -Action first-test
#   .\Run-P51CTL.ps1 -SelfTest                     # offline, against the protocol model; no hardware
param([string]$Port = "", [ValidateSet("probe", "first-test")][string]$Action = "first-test", [switch]$SelfTest, [string]$Out = ".\p51ctl_runs")
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$py = (Get-Command py -ErrorAction SilentlyContinue)
if ($py) { $python = @("py", "-3") } else { $python = @("python") }
if (-not $SelfTest) {
    & $python[0] $python[1..9] -c "import serial" 2>$null
    if ($LASTEXITCODE -ne 0) { & $python[0] $python[1..9] -m pip install --user pyserial }
    if ($Port -eq "") { Write-Error "Give -Port COMn (Device Manager, Ports)"; exit 2 }
    & $python[0] $python[1..9] "$here\p51ctl_host.py" --port $Port $Action --out $Out
} else {
    & $python[0] $python[1..9] "$here\p51ctl_host.py" --selftest $Action --out $Out
}
exit $LASTEXITCODE
