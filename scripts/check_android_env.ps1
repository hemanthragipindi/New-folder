$sdk = Join-Path $env:LOCALAPPDATA "Android\Sdk"
Write-Host "SDK path: $sdk"
if (Test-Path "$sdk\build-tools") {
    $bt = Get-ChildItem "$sdk\build-tools" | Select-Object -ExpandProperty Name
    Write-Host "Build tools: $($bt -join ', ')"
}
if (Test-Path "$sdk\platforms") {
    $pf = Get-ChildItem "$sdk\platforms" | Select-Object -ExpandProperty Name
    Write-Host "Platforms: $($pf -join ', ')"
}
$adb = Join-Path $sdk "platform-tools\adb.exe"
if (Test-Path $adb) {
    Write-Host "ADB Found at $adb"
    & $adb devices
} else {
    Write-Host "ADB not found"
}
$emulator = Join-Path $sdk "emulator\emulator.exe"
if (Test-Path $emulator) {
    Write-Host "Emulator Found. Listing AVDs:"
    & $emulator -list-avds
} else {
    Write-Host "Emulator not found"
}
