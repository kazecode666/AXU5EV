param(
    [Parameter(Mandatory)][string]$OutputDirectory,
    [string]$VivadoBin = 'E:/AMDDesignTools/2026.1/Vivado/bin'
)

$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../../..')).Path
if (Test-Path -LiteralPath $OutputDirectory) {
    throw 'Choose a new output directory to preserve prior simulation evidence.'
}
$output = (New-Item -ItemType Directory -Path $OutputDirectory).FullName

Push-Location -LiteralPath $output
try {
    & (Join-Path $VivadoBin 'xvlog.bat') -sv `
        "$repo/hardware/axu5ev/an706/rtl/an706_capture.sv" `
        "$PSScriptRoot/ad7606_model.sv" "$PSScriptRoot/an706_capture_tb.sv"
    if ($LASTEXITCODE -ne 0) { throw 'xvlog failed' }
    & (Join-Path $VivadoBin 'xelab.bat') -debug typical an706_capture_tb -s an706_capture_sim
    if ($LASTEXITCODE -ne 0) { throw 'xelab failed' }
    $waveformScript = (Join-Path $PSScriptRoot 'waveform.tcl').Replace('\', '/')
    & (Join-Path $VivadoBin 'xsim.bat') an706_capture_sim -tclbatch $waveformScript
    if ($LASTEXITCODE -ne 0) { throw 'xsim failed' }
    if (!(Select-String -Path 'xsim.log' -Pattern '^AN706_CAPTURE_PASS ' -Quiet)) {
        throw 'No terminal AN706_CAPTURE_PASS in xsim.log'
    }
} finally {
    Pop-Location
}
