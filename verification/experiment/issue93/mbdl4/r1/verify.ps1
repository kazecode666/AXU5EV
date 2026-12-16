param([string]$Folder=$PSScriptRoot, [switch]$Studio,
      [string]$Python='D:/Project/AXU5EV/.runtime/studio/venv/Scripts/python.exe')
$ErrorActionPreference='Stop'
$reference=Get-Content -LiteralPath "$PSScriptRoot/manifest.json" -Raw | ConvertFrom-Json
$local=Get-Content -LiteralPath "$Folder/manifest.json" -Raw | ConvertFrom-Json
if ($reference.application_id -ne '0x4158520a' -or $local.application_id -ne $reference.application_id -or
    $reference.kind -ne 'MBDL4_CONTROL' -or $local.kind -ne $reference.kind -or
    !$reference.sha256.'ax04b_an706.bit' -or !$reference.sha256.'ax04b_realtime.elf') {
    throw 'Candidate mismatch'
}
foreach ($item in $reference.sha256.PSObject.Properties) {
    $path=Join-Path $Folder $item.Name
    if ($item.Value -ne $local.sha256.($item.Name) -or
        (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $item.Value) {
        throw "SHA256 mismatch $path"
    }
}
Write-Output 'MBDL4_CONTROL_VERIFIED'
if ($Studio) {
    $root=Resolve-Path "$PSScriptRoot/../../../../.."
    if (!(Test-Path "$root/scripts/motor_control_studio/window.py")) {throw 'Launch Studio from repository verify.ps1'}
    Push-Location $root
    try {
        & $Python -m scripts.motor_control_studio
        if ($LASTEXITCODE) {throw 'Studio failed'}
    } finally {Pop-Location}
}
