# Fresh output only. No device discovery, programming or debugger.
param([Parameter(Mandatory)][string]$Base,
      [Parameter(Mandatory)][string]$Candidate,
      [Parameter(Mandatory)][ValidateSet('relcon','encon','control')][string]$Profile,
      [string]$Vivado='vivado')
$ErrorActionPreference='Stop'
$root=(Resolve-Path "$PSScriptRoot/../../..").Path
$base=(Resolve-Path $Base).Path
$candidate=[IO.Path]::GetFullPath($Candidate)
if(Test-Path -LiteralPath $candidate){throw 'Preserve previous run. Use a new candidate.'}
$vendor=(Resolve-Path "$base/.runtime/ax03b2/vendor_ps/design_1.bd").Path
# The E3 selector must not leak into subsequent production builds.
$keys='MC_FOC_DIR','MC_E3','MC_ID','MC_IQ','MC_HASH','MC_AN706_PREPROCESS_LIST','MC_AX04B',
      'MC_AUTO','MC_ENCODER','MC_PWM','MC_AX05A','MC_MBDL4','MC_T11','MC_QEP_DEBUG'
$previous=@{}
foreach ($key in $keys){$previous[$key]=[Environment]::GetEnvironmentVariable($key)}
try {
    $env:MC_FOC_DIR=(Resolve-Path "$base/.runtime/MotorProtection/hdl/AXU5EV_Experiment_FOC").Path
    $params="$root/generated/experiment/MotorControl/r5/motor_params.h"
    if((Get-FileHash $params).Hash -ne (Get-FileHash "$base/.runtime/MotorProtection/motor_params.h").Hash){
        throw 'E2 parameter header mismatch'
    }
    $header=Get-Content $params -Raw
    if($header -notmatch '#define MC_TRIP_READY 0\b'){throw 'Unexpected protection config'}
    foreach ($key in 'ID_Q24','IQ_Q24','PL_HASH'){
        if($header -notmatch "#define MC_$key (\d+)u"){throw $key}
        Set-Item "Env:MC_$(($key -replace '_Q24','') -replace 'PL_','')" $Matches[1]
    }
    $env:MC_E3=@{relcon='1';encon='2';control='3'}[$Profile]
    $env:MC_AN706_PREPROCESS_LIST="$root/verification/experiment/issue91/an706_candidate_sources.list"
    $env:MC_AX04B='AN706'
    $env:MC_AUTO=$env:MC_ENCODER=$env:MC_PWM=$env:MC_AX05A=$env:MC_MBDL4='1'
    $env:MC_T11=$env:MC_QEP_DEBUG='0'
    New-Item -ItemType Directory $candidate | Out-Null
    Push-Location $candidate
    try {
        & $Vivado -mode batch -source "$root/hardware/axu5ev/motor_control/build.tcl" -tclargs "$candidate/hardware" an706_candidate $vendor
        if ($LASTEXITCODE -or !(Test-Path hardware/ax04b_an706.xsa)){throw 'Vivado failed'}
        Set-Content -Path hardware/e3_profile.txt -Value $Profile -Encoding ascii
    } finally {Pop-Location}
} finally {
    foreach ($key in $keys){[Environment]::SetEnvironmentVariable($key,$previous[$key])}
}
