param([Parameter(Mandatory)]$Trace,[Parameter(Mandatory)]$OutputDir,
      $Bin='E:/AMDDesignTools/2026.1/Vivado/bin')
$ErrorActionPreference='Stop'
$root=(Resolve-Path "$PSScriptRoot/../../../..").Path
$inputs=@(Get-ChildItem "$root/generated/experiment/ax04_01/pl/AXU5EV_Experiment_Angle_HDL/AX04_Angle_*.sv" | ForEach-Object FullName)
$inputs+="$root/generated/experiment/ax04b_01/pl/AXU5EV_Experiment_Control_Angle_HDL/AX04B_Angle_Control_Angle.sv"
$inputs+="$PSScriptRoot/replay.sv"
New-Item -ItemType Directory $OutputDir | Out-Null
foreach($i in 0,1){Copy-Item -LiteralPath "$Trace/packets$i.hex" -Destination $OutputDir}
Push-Location $OutputDir
try {
    & "$Bin/xvlog.bat" -sv @inputs
    if ($LASTEXITCODE) {throw 'xvlog'}
    & "$Bin/xelab.bat" work.replay -s replay
    if ($LASTEXITCODE) {throw 'xelab'}
    & "$Bin/xsim.bat" replay -runall
    if ($LASTEXITCODE -or @(Select-String '^R5_ANGLE_PASS' xsim.log).Count -ne 2) {throw 'angle replay failed'}
} finally {Pop-Location}
