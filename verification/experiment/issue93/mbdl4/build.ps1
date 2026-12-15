param([Parameter(Mandatory)]$Candidate,[Parameter(Mandatory)]$Vendor)
$ErrorActionPreference='Stop'
if (Test-Path $Candidate) {throw 'Use a fresh candidate directory'}
$root=(Resolve-Path "$PSScriptRoot/../../../..").Path
$env:MC_AN706_PREPROCESS_LIST="$root/verification/experiment/issue91/an706_candidate_sources.list"
$env:MC_AX04B='AN706'
$env:MC_AUTO=$env:MC_ENCODER=$env:MC_PWM=$env:MC_AX05A=$env:MC_MBDL4='1'
$env:MC_T11='0'
New-Item -ItemType Directory $Candidate | Out-Null
Push-Location $Candidate
try {
 & E:/AMDDesignTools/2026.1/Vivado/bin/vivado.bat -mode batch -source "$root/hardware/axu5ev/motor_control/build.tcl" -tclargs "$Candidate/hardware" an706_candidate $Vendor
 if ($LASTEXITCODE) {throw 'Vivado failed'}
} finally {Pop-Location}
