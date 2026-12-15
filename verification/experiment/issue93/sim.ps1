param([Parameter(Mandatory)]$Out)
$ErrorActionPreference='Stop'
$src=(Resolve-Path "$PSScriptRoot/../../../hardware/axu5ev").Path
$rtl="$src/motor_control/rtl"
$bin="E:/AMDDesignTools/2026.1/Vivado/bin"
New-Item -ItemType Directory $Out | Out-Null
Push-Location $Out
try {
 & "$bin/xvlog.bat" -sv "$rtl/pwm/pwm_timebase.sv" "$rtl/pwm/pwm_three_phase.sv" "$src/pwm_test/scope.sv" "$src/pwm_test/top.sv" "$rtl/top/t11_sequence.sv" "$PSScriptRoot/scope_tb.sv"
 if ($LASTEXITCODE) {throw 'compile'}
 & "$bin/xelab.bat" scope_tb -s t11
 if ($LASTEXITCODE) {throw 'elaboration'}
 & "$bin/xsim.bat" t11 -runall
 if ($LASTEXITCODE -or !(Select-String -LiteralPath xsim.log -Pattern 'T11_SCOPE_AND_SEQUENCE_PASS') -or (Select-String -LiteralPath xsim.log -Pattern 'Fatal:|Error:')) {throw 'simulation'}
} finally {Pop-Location}
