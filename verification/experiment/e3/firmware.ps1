# Offline only. Build the platform from this exact XSA, then the dual apps.
param([Parameter(Mandatory)][string]$Base,
      [Parameter(Mandatory)][string]$Candidate,
      [Parameter(Mandatory)][ValidatePattern('^[A-Za-z0-9]+$')][string]$Run,
      [string]$Vitis='vitis')
$ErrorActionPreference='Stop'
$root=(Resolve-Path "$PSScriptRoot/../../..").Path
$candidate=(Resolve-Path -LiteralPath $Candidate).Path
if(Test-Path "$candidate/$Run"){throw 'Use a fresh application run'}
if($env:E2_RUN){throw 'Use a fresh shell without E2_RUN'}
$oldBase=$env:E2_BASE
$oldCandidate=$env:E3_CANDIDATE
$oldRun=$env:E3_RUN
$env:E2_BASE=(Resolve-Path -LiteralPath $Base).Path
$env:E3_CANDIDATE=$candidate
$env:E3_RUN=$Run
Push-Location $candidate
try {
    if(!(Test-Path 'platform/dual/export/.buildstatus')){
        & $Vitis -s "$root/scripts/a53_ro.py"
        if ($LASTEXITCODE -or !(Test-Path 'platform/dual/export/.buildstatus')){throw 'E3 platform failed'}
    }
    & $Vitis -s "$root/scripts/a53_ro.py"
    if ($LASTEXITCODE -or !(Test-Path "$Run/network/_ide/launch.json")){throw 'E3 app build failed'}
    & python "$root/scripts/check_a53_ro.py" --e3 $candidate $Run
    if ($LASTEXITCODE){throw 'E3 pair failed'}
} finally {
    Pop-Location
    $env:E2_BASE=$oldBase
    $env:E3_CANDIDATE=$oldCandidate
    $env:E3_RUN=$oldRun
}
