param([Parameter(Mandatory)]$Candidate)
$ErrorActionPreference='Stop'
$root=(Resolve-Path "$PSScriptRoot/../../../..").Path
$env:MOTOR_CONTROL_CONFIG="$root/firmware/r5/motor_control/build_config.mbdl4.json"
$env:MOTOR_CONTROL_AN706_CANDIDATE=(Resolve-Path $Candidate).Path
Push-Location $root
try {
 & E:/AMDDesignTools/2026.1/Vitis/bin/vitis.bat -s scripts/motor_control_build.py
 if ($LASTEXITCODE) {throw 'Vitis failed'}
 python scripts/motor_control_build.py --check-startup
 if ($LASTEXITCODE) {throw 'startup validation failed'}
} finally {Pop-Location}
