# Offline only. Build the platform from this exact XSA, then the dual apps.
param([Parameter(Mandatory)][string]$Base,
      [Parameter(Mandatory)][string]$Candidate,
      [Parameter(Mandatory)][ValidatePattern('^[A-Za-z0-9]+$')][string]$Run,
      [string]$Vitis='vitis')
$ErrorActionPreference='Stop'
$root=(Resolve-Path "$PSScriptRoot/../../..").Path
$candidate=(Resolve-Path -LiteralPath $Candidate).Path
if(Test-Path "$candidate/$Run"){throw 'Use a fresh application run'}
if($env:E2_RUN -or $env:E3_CANDIDATE){throw 'Use a fresh shell without E2_RUN or E3_CANDIDATE'}
$oldBase=$env:E2_BASE
$oldCandidate=$env:E4_CANDIDATE
$oldRun=$env:E4_RUN
$env:E2_BASE=(Resolve-Path -LiteralPath $Base).Path
$env:E4_CANDIDATE=$candidate
$env:E4_RUN=$Run
Push-Location $candidate
try {
    if(!(Test-Path 'platform/dual/export/.buildstatus')){
        & $Vitis -s "$root/scripts/a53_ro.py"
        if ($LASTEXITCODE -or !(Test-Path 'platform/dual/export/.buildstatus')){throw 'E4 platform failed'}
    }
    & $Vitis -s "$root/scripts/a53_ro.py"
    if ($LASTEXITCODE -or !(Test-Path "$Run/network/_ide/launch.json")){throw 'E4 app build failed'}
    & python "$root/scripts/check_a53_ro.py" --e4 $candidate $Run
    if ($LASTEXITCODE){throw 'E4 pair failed'}
} finally {
    Pop-Location
    $env:E2_BASE=$oldBase
    $env:E4_CANDIDATE=$oldCandidate
    $env:E4_RUN=$oldRun
}
