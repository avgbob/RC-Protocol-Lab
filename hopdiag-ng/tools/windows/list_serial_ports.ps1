# HOPDIAG-NG: list serial (COM) ports and the USB devices that matter, WITHOUT opening any of them.
# Reads Windows' device list only (CIM class Win32_PnPEntity). Sends nothing to any device and changes nothing.
# Writes port-inventory-<date>-<time>.txt and .json into Documents\HOPDIAG-NG Collections (or the folder given).
param([string]$OutDir = (Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'HOPDIAG-NG Collections'))
$ErrorActionPreference = 'Stop'

$known = @{
  '1EAF:0004' = 'STM32 MULTI-Module USB serial (IRX4 Plus or similar). FIRMWARE UNKNOWN: MultiProtocol and HOPDIAG 3.x can transmit'
  '1EAF:0003' = 'STM32 MULTI-Module in its USB bootloader (flashing mode)'
  '10C4:EA60' = 'Silicon Labs CP210x: Sonoff ZBDongle-P candidate (many other devices use this chip)'
  '1A86:55D4' = 'WCH CH9102 (Sonoff ZBDongle-E: not a supported bench)'
  '1A86:55D3' = 'WCH CH343 (MPM v2 module)'
  '1A86:7523' = 'WCH CH340 USB-UART adapter'
  '0403:6001' = 'FTDI USB-UART adapter'
  '0483:5740' = 'STM32 virtual COM port (could be a radio)'
  '0483:DF11' = 'STM32 DFU bootloader'
  '0451:BEF3' = 'TI XDS110 (LaunchPad)'
}

$devices = Get-CimInstance -ClassName Win32_PnPEntity |
  Where-Object { ($_.Name -match '\(COM\d+\)') -or ($_.DeviceID -match 'VID_(1EAF|10C4|1A86|0403|0483|0451)') }

$rows = foreach ($d in $devices) {
  $vp = ''
  if ($d.DeviceID -match 'VID_([0-9A-Fa-f]{4})&PID_([0-9A-Fa-f]{4})') { $vp = ($Matches[1] + ':' + $Matches[2]).ToUpper() }
  $com = ''
  if ($d.Name -match '\((COM\d+)\)') { $com = $Matches[1] }
  $cand = 'not used by HOPDIAG-NG'
  if ($known.ContainsKey($vp)) { $cand = $known[$vp] }
  [pscustomobject]@{
    port = $com; vid_pid = $vp; candidate = $cand; name = $d.Name; manufacturer = $d.Manufacturer
    status = $d.Status; present = $d.Present; service = $d.Service; device_id = $d.DeviceID
    hardware_ids = (@($d.HardwareID) -join ' ')
  }
}

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$base = Join-Path $OutDir ('port-inventory-' + $stamp)
$doc = [pscustomobject]@{
  format = 'hdng-port-inventory/1'; utc = (Get-Date).ToUniversalTime().ToString('o')
  os = [Environment]::OSVersion.VersionString; ports_opened = 0
  method = 'Win32_PnPEntity device list only; no port opened'; devices = @($rows)
}
$doc | ConvertTo-Json -Depth 4 | Set-Content -Encoding UTF8 -Path ($base + '.json')
$table = @($rows) | Sort-Object port | Format-Table -AutoSize port, vid_pid, candidate, name, status | Out-String -Width 250
Set-Content -Encoding UTF8 -Path ($base + '.txt') -Value $table
Write-Host $table
Write-Host ('Saved: ' + $base + '.txt and .json  (no port was opened)')
