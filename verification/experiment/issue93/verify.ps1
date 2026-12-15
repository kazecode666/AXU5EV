param([Parameter(Mandatory)][ValidateSet('scope','motor')]$Kind,
      [Parameter(Mandatory)]$Folder, [switch]$Studio)
$ErrorActionPreference='Stop'
$reference=Get-Content -Raw -LiteralPath "$PSScriptRoot/${Kind}_manifest.json" | ConvertFrom-Json
$local=Get-Content -Raw -LiteralPath "$Folder/manifest.json" | ConvertFrom-Json
if ($local.kind -ne $Kind -or $reference.kind -ne $Kind) {throw 'Candidate mismatch'}
foreach ($entry in $reference.sha256.PSObject.Properties) {
 $file=Join-Path $Folder $entry.Name
 if ($entry.Value -ne $local.sha256.($entry.Name) -or
     (Get-FileHash -Algorithm SHA256 -LiteralPath $file).Hash -ne $entry.Value) {
  throw "SHA256 mismatch $file"
 }
}
Write-Output "T11_VERIFIED $Kind"
if ($Studio) {
 if ($Kind -ne 'motor') {throw 'PWM_TEST uses only the VIO console'}
 Push-Location "$PSScriptRoot/../../.."
 try {
  & D:/Project/AXU5EV/.runtime/studio/venv/Scripts/python.exe -m scripts.motor_control_studio
  if ($LASTEXITCODE) {throw 'Studio failed'}
 } finally {Pop-Location}
}
