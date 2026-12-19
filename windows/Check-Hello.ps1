[CmdletBinding()]
param([switch]$OpenSettings)
$ErrorActionPreference = 'Stop'
if ($env:OS -ne 'Windows_NT') { throw 'Windows is required.' }
try {
    $os = Get-CimInstance -ClassName Win32_OperatingSystem
    Write-Host "$($os.Caption) build $($os.BuildNumber)"
} catch { Write-Warning 'Windows version unavailable.' }
try {
    $service = Get-Service -Name WbioSrvc
    Write-Host "Windows Biometric Service: $($service.Status) / $($service.StartType)"
    if ($service.StartType -eq 'Disabled') {
        Write-Warning 'Biometric service disabled. Check with your administrator.'
    }
} catch { Write-Warning 'Biometric service status unavailable.' }
try {
    $devices = @(Get-PnpDevice -PresentOnly | Where-Object {
        $_.Class -in @('Biometric','Camera','Image')
    })
    if ($devices.Count) {
        $devices | Select-Object Class,FriendlyName,Status | Format-Table -AutoSize | Out-Host
    } else { Write-Warning 'No camera or biometric device listed in the checked classes.' }
} catch { Write-Warning 'Device list unavailable. Check Device Manager.' }
Write-Host 'Device names do not establish Hello compatibility. Check Sign-in options.'
Write-Host 'Windows Hello Face is facial recognition. Iris-only login requires specific vendor support.'
if ($OpenSettings) { Start-Process 'ms-settings:signinoptions' }
