param([Parameter(Mandatory)][string]$Run,
      [string]$Vendor='D:/Project/AXU5EV/.runtime/ax03b2/vendor_ps/design_1.bd')
$ErrorActionPreference='Stop'
$root=(Resolve-Path "$PSScriptRoot/../..").Path
$Run=(Resolve-Path -LiteralPath $Run).Path
if($Run -match '_test$'){throw 'Offline feedback fixtures cannot be packaged'}
$candidate="$Run/Drive/MBDL4_CONTROL"
if(Test-Path $candidate){throw 'Choose a new run folder'}
$d="$root/verification/experiment/issue93/mbdl4"
. "$PSScriptRoot/pl_env.ps1" $Run
$target="$root/generated/experiment/MotorControl/r5"
$names=Get-ChildItem "$Run/r5" -File | Where-Object Extension -In '.c','.h' | ForEach-Object Name
$old=Get-ChildItem $target -File | Where-Object { $_.Extension -in '.c','.h' -and $_.Name -ne 'motor_params.h' } | ForEach-Object Name
if(Compare-Object $old $names){throw 'Review changed ERT file set before importing'}
$header=Get-Content "$Run/r5/AXU5EV_Motor_Control_System.h" -Raw
if($header -notmatch 'Model version\s+: (\d+\.\d+)'){throw 'Missing model version'}
$version=$Matches[1]
$config="$root/firmware/r5/motor_control/build_config.mbdl4.json"
$body=(Get-Content $config -Raw) -replace '"model_version": "[\d.]+"',('"model_version": "'+$version+'"')
[IO.File]::WriteAllText($config,$body)
Copy-Item "$Run/r5/*.c","$Run/r5/*.h","$Run/motor_params.h" $target
Copy-Item "$Run/motor.json" "$root/scripts/motor_control_studio"
Copy-Item "$env:MC_FOC_DIR/AX04_FOC_FOC_DUT.sv" "$root/generated/experiment/MotorControl/FOC"
& "$d/build.ps1" $candidate $Vendor
Push-Location $Run
try {
    & E:/AMDDesignTools/2026.1/Vivado/bin/vivado.bat -mode batch -source "$d/r1/timing.tcl" -tclargs "$candidate/hardware"
    if($LASTEXITCODE){throw 'Timing report failed'}
} finally {Pop-Location}
& "$d/firmware.ps1" $candidate
python "$PSScriptRoot/package.py" $candidate "$Run/bundle"
if($LASTEXITCODE){throw 'Packaging failed'}
& "$Run/bundle/verify.ps1"
