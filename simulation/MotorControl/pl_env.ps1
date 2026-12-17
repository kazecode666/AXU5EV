param([Parameter(Mandatory)][string]$Run)
$ErrorActionPreference='Stop'
$Run=(Resolve-Path -LiteralPath $Run).Path
$env:MC_FOC_DIR="$Run/hdl/AXU5EV_Experiment_FOC"
$env:MC_AN706_PREPROCESS_LIST=(Resolve-Path "$PSScriptRoot/../../verification/experiment/issue91/an706_candidate_sources.list").Path
$cfg=Get-Content "$Run/params.json" -Raw | ConvertFrom-Json
$env:MC_ID=[string][int]$cfg.id_q24
$env:MC_IQ=[string][int]$cfg.iq_q24
$env:MC_HASH=python "$PSScriptRoot/params.py" $Run --release
if($LASTEXITCODE){throw 'Parameter export failed'}
