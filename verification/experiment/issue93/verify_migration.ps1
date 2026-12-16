param([switch]$Studio)
$ErrorActionPreference='Stop'
$runtime='D:/Project/AXU5EV/.runtime'
$archive="$runtime/migrate95"
$tools="$archive/pr95/verification/experiment/issue93"
& "$tools/verify.ps1" scope "$runtime/t11_93/PWM_TEST"
& "$tools/verify.ps1" motor "$runtime/t11_93/T11_MOTOR"
& "$tools/mbdl4/verify.ps1" "$runtime/t11_93_drive/MBDL4_CONTROL"
foreach ($entry in @(
    @{Root='pr94';Config='t11';Folder='t11_93/M2/T11_MOTOR'},
    @{Root='pr95';Config='mbdl4';Folder='t11_93_drive/B1/MBDL4_CONTROL'}
)) {
    $src="$archive/$($entry.Root)"
    $config="$src/firmware/r5/motor_control/build_config.$($entry.Config).json"
    $folder="$runtime/$($entry.Folder)"
    $result = python -c "import os,sys,runpy; os.environ.update(MOTOR_CONTROL_CONFIG=sys.argv[1],MOTOR_CONTROL_AN706_CANDIDATE=sys.argv[2]);sys.path.insert(0,sys.argv[3]);sys.argv=['motor_control_build.py','--check-startup'];runpy.run_path(sys.path[0]+'/motor_control_build.py',run_name='__main__')" $config $folder "$src/scripts"
    if ($LASTEXITCODE) {throw "Startup check failed for $folder"}
    $info=($result -join [Environment]::NewLine) | ConvertFrom-Json
    if (!$info.sources_match -or !$info.matching_embedded_bit -or $info.workspace -ne "$folder/vitis") {
        throw "Workspace mismatch for $folder"
    }
    Write-Output "OFFLINE_OK $($info.launch) $($info.workspace)"
}
if ($Studio) {
    Push-Location "$archive/pr95"
    try {
        & "$runtime/studio/venv/Scripts/python.exe" -m scripts.motor_control_studio
        if ($LASTEXITCODE) {throw 'Studio failed'}
    } finally {Pop-Location}
}
