[CmdletBinding()]
param([ValidateSet('chain','mapper','timing-preflight','ax04b-chain','ax04b-axi','an706-e4','an706-e3','an706-mbdl4','an706-t11','an706-chain','an706-calibration','an706-continuous','an706-reverse','pwm-carrier')][string]$Suite='chain',[string]$RunDir,[string]$Vectors,
      [string]$VivadoBin='E:/AMDDesignTools/2026.1/Vivado/bin',
      [ValidateSet('SELFTEST','REAL')][string]$Ax04bMode='SELFTEST',
      [ValidateSet(1,2,3)][int]$E3Profile=3,[switch]$E4ZeroReplay,[switch]$E4Cancel,[switch]$BadAdoptionExpectation,[switch]$Ax05aObservation,[switch]$RealQep,[switch]$QepDebug,
      [ValidateSet('none','missing-phase','short-deadtime')][string]$PwmMutation='none')
$ErrorActionPreference='Stop'
if($PwmMutation -ne 'none' -and $Suite -ne 'pwm-carrier'){throw 'PWM mutations require pwm-carrier'}
$axRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
if(-not $RunDir){
 $localDirectory=if($Suite.StartsWith('ax04b-')){'.runtime/experiment/ax04b'}else{'.runtime/motor_control'}
 $RunDir=Join-Path (Join-Path $axRoot $localDirectory) ('rtl_'+[guid]::NewGuid().ToString('N'))
}
$RunDir=[IO.Path]::GetFullPath($RunDir)
if(Test-Path -LiteralPath $RunDir){throw 'RunDir exists; choose a new directory to preserve previous results'}
New-Item -ItemType Directory -Path $RunDir -Force | Out-Null
function Quote-B2([string]$value){
 if($value -match '["&|<>^%!\r\n]'){throw 'Unsupported tool argument metacharacter'}
 return '"'+$value+'"'
}
function Invoke-B2Tool([string]$name,[string[]]$Arguments,[string]$Directory){
 $bat=Join-Path $VivadoBin ($name+'.bat')
 if(-not (Test-Path -LiteralPath $bat)){throw "Missing tool: $bat"}
 $words=@((Quote-B2 $bat))+@($Arguments|ForEach-Object{Quote-B2 $_})
 $psi=[Diagnostics.ProcessStartInfo]::new()
 $psi.FileName=$env:ComSpec;$psi.Arguments='/d /s /c "'+($words -join ' ')+'"'
 $psi.WorkingDirectory=$Directory;$psi.UseShellExecute=$false;$psi.CreateNoWindow=$true
 $psi.RedirectStandardOutput=$true;$psi.RedirectStandardError=$true
 $process=[Diagnostics.Process]::new();$process.StartInfo=$psi
 if(-not $process.Start()){throw "$name failed to start"}
 $stdout=$process.StandardOutput.ReadToEndAsync();$stderr=$process.StandardError.ReadToEndAsync()
 $timeout=if($Suite -in @('an706-e4','an706-e3','an706-mbdl4','an706-calibration','an706-continuous') -and $name -eq 'xsim'){4500000}else{300000}
 $finished=$process.WaitForExit($timeout)
 if(-not $finished){$process.Kill();throw "$name timed out"}
 $output=$stdout.GetAwaiter().GetResult()+[Environment]::NewLine+$stderr.GetAwaiter().GetResult()
 [IO.File]::WriteAllText((Join-Path $Directory ($name+'.console.log')),$output,[Text.UTF8Encoding]::new($false))
 if($process.ExitCode -ne 0 -or $output -match '(?im)^(ERROR:|FATAL:|Fatal:|Error:).*'){
  Write-Output ($output -split '\r?\n' | Select-Object -Last 20)
  throw "$name failed; see $Directory"
 }
 return $output
}
# Compile the same explicit handwritten/generated manifest as the board entry.
$manifest=Join-Path $axRoot 'hardware/axu5ev/motor_control/sources.list'
$sources=@(Get-Content -LiteralPath $manifest | ForEach-Object {
 $entry=$_ -split '\|',2
 if($entry[0] -in @('handwritten','generated','generated_foc')) {Join-Path $axRoot $entry[1]}
})
$defines=@()
$generics=@()
if($BadAdoptionExpectation -and $Suite -ne 'timing-preflight'){throw 'Counterexample is only for timing-preflight'}
if($Ax05aObservation -and $Suite -ne 'ax04b-chain'){throw 'AX05A observation uses ax04b-chain'}
if($QepDebug -and -not $RealQep){throw 'QepDebug uses the RealQep stimulus'}
if($RealQep -and ($Suite -ne 'ax04b-chain' -or $Ax04bMode -ne 'REAL' -or -not $Ax05aObservation)){
 throw 'RealQep requires ax04b-chain, REAL and Ax05aObservation'
}
$an706=$Suite -in @('an706-e4','an706-e3','an706-mbdl4','an706-t11','an706-chain','an706-calibration','an706-continuous','an706-reverse')
if($Suite -eq 'ax04b-chain' -or $an706){
 $experimentKinds=if($an706){@('handwritten','experiment','an706')}else{@('handwritten','experiment')}
 $sources=@(Get-Content -LiteralPath $manifest | ForEach-Object {
  $entry=$_ -split '\|',2
  if($an706 -and $env:MC_AN706_PREPROCESS_LIST -and $entry[0] -eq 'an706' -and $entry[1] -like 'generated/*'){return}
  if($entry[0] -in $experimentKinds) {
   $relative=$entry[1]
   if(($Ax05aObservation -or $an706) -and (Split-Path -Leaf $relative) -in @(
       'AX04_FOC_FOC_DUT.sv','AX04_FOC_Id.sv','AX04_FOC_dq_voltage_limiter.sv')){
    $relative=$relative.Replace('generated/experiment/ax04_01/pl/AXU5EV_Experiment_FOC/',
      'generated/experiment/ax05a_03/pl/AXU5EV_Experiment_FOC/')
   }
   if($Suite -in @('an706-e4','an706-mbdl4','an706-e3') -and (Split-Path -Leaf $relative) -like 'AX04_FOC_*'){
    Join-Path $env:MC_FOC_DIR (Split-Path -Leaf $relative)
   } else {Join-Path $axRoot $relative}
  }
 })
 $top='ax04b_chain_tb';$defines=@('-d','AX04B_EXPERIMENT')
 if($an706){
  $top='an706_chain_tb'
  if($env:MC_AN706_PREPROCESS_LIST){
   $sources = @(Get-Content -LiteralPath $env:MC_AN706_PREPROCESS_LIST | ForEach-Object {
    $entry=$_ -split '\|',2
    if($entry[0] -ne 'generated' -or [IO.Path]::GetExtension($entry[1]) -ne '.sv'){
     throw "Expected an AN706-only generated_sources.list: $_"
    }
    if([IO.Path]::IsPathRooted($entry[1])){$entry[1]}else{Join-Path $axRoot $entry[1]}
   }) + $sources
  }
  $sources += @(Join-Path $axRoot 'verification/adc/an706/ad7606_model.sv')
  $sources += @(Join-Path $axRoot 'verification/experiment/an706_t4/an706_chain_tb.sv')
  if($Suite -eq 'an706-e4'){
   if(!$env:MC_AN706_PREPROCESS_LIST -or [int]$env:E4_U_Q24 -le 0 -or $env:E4_I_TRIP_Q24 -notin @('0','25165824')){
    throw 'Select T10 and an E4 disabled or offline-only test profile'
   }
   $top='e4_control_tb'
   $sources += @(Join-Path $axRoot 'simulation/MotorControl/peak_tb.sv')
   $sources += @(Join-Path $axRoot 'verification/experiment/e4/rtl/e4_history_tb.sv')
   $sources += @(Join-Path $axRoot 'verification/experiment/e4/rtl/e4_control_tb.sv')
   $defines+=@('-d','E4_CONTROL','-d',"E4_U_Q24=$env:E4_U_Q24",'-d',"E4_I_TRIP_Q24=$env:E4_I_TRIP_Q24",
    '-d',"MC_ID=$env:MC_ID",'-d',"MC_IQ=$env:MC_IQ",'-d',"MC_HASH=$env:MC_HASH")
  }
  if($Suite -eq 'an706-e3'){
   if(!$env:MC_AN706_PREPROCESS_LIST){throw 'Select T10 sources'}
   if($E3Profile -eq 3){
    $top='e3_control_tb'
   }else{
    $top='e3_tb'
    $generics=@('-generic_top',"PROFILE=$E3Profile")
   }
   $sources += @(Join-Path $axRoot "verification/experiment/e3/$top.sv")
   $defines+=@('-d',"MC_ID=$env:MC_ID",'-d',"MC_IQ=$env:MC_IQ",'-d',"MC_HASH=$env:MC_HASH")
  }
  if($Suite -eq 'an706-mbdl4'){
   if(!$env:MC_AN706_PREPROCESS_LIST){throw 'Select T10 sources'}
   $generics=@('-generic_top','MBDL4=1')
   $defines+=@('-d',"MC_ID=$env:MC_ID",'-d',"MC_IQ=$env:MC_IQ",'-d',"MC_HASH=$env:MC_HASH")
   if($Vectors){
    Copy-Item -LiteralPath $Vectors -Destination (Join-Path $RunDir 'windows.hex')
    $generics+=@('-generic_top','REPLAY=1')
   }
  }
  if($Suite -eq 'an706-t11'){
   if(!$env:MC_AN706_PREPROCESS_LIST){throw 'Select T10 sources'}
   $sources += @(Join-Path $axRoot 'hardware/axu5ev/motor_control/rtl/top/t11_sequence.sv')
   $generics=@('-generic_top','T11=1')
  }
  if($Suite -eq 'an706-reverse'){$generics=@('-generic_top','ENCODER_REVERSE=1')}
  if($Suite -eq 'an706-calibration'){$generics=@('-generic_top','CAL_ONLY=1')}
  if($Suite -eq 'an706-continuous'){$generics=@('-generic_top','CONTINUOUS_FRAMES=512')}
 }else{
  $sources += @(Join-Path $axRoot 'verification/experiment/ax04b/ax04b_chain_tb.sv')
 }
 if($Ax05aObservation -or $an706){$defines+=@('-d','AX05A_FOC_OBSERVATION')}
 if($Ax04bMode -eq 'REAL' -and -not $an706){$generics=@('-generic_top','SELFTEST=0')}
 if($RealQep){$generics+=@('-generic_top','REAL_QEP=1')}
 if($QepDebug){$defines+=@('-d','AX04B_QEP_DEBUG')}
}elseif($Suite -eq 'pwm-carrier'){
 $sources=@(
  (Join-Path $axRoot 'hardware/axu5ev/motor_control/rtl/pwm/pwm_timebase.sv'),
  (Join-Path $axRoot 'hardware/axu5ev/motor_control/rtl/pwm/pwm_three_phase.sv'),
  (Join-Path $axRoot 'verification/experiment/issue89/pwm_carrier_tb.sv'))
 $top='pwm_carrier_tb'
 if($PwmMutation -eq 'missing-phase'){$generics=@('-generic_top','MUTATION=1')}
 if($PwmMutation -eq 'short-deadtime'){$generics=@('-generic_top','MUTATION=2')}
}elseif($Suite -eq 'ax04b-axi'){
 $sources=@((Join-Path $axRoot 'hardware/axu5ev/motor_control/rtl/axi/ax04b_realtime_axi.sv'),
            (Join-Path $axRoot 'verification/experiment/ax04b/ax04b_realtime_axi_tb.sv'))
 $top='ax04b_realtime_axi_tb'
}elseif($Suite -eq 'timing-preflight'){
 $sources += @(Join-Path $axRoot 'verification/motor_control/timing_tb.sv')
 $top='timing_tb';$defines=@('-d','MC_TIMING_RTL')
}elseif($Suite -eq 'mapper'){
 if(-not $Vectors -or -not (Test-Path -LiteralPath $Vectors)){throw 'Pass the model-generated duty vectors file'}
 Copy-Item -LiteralPath $Vectors -Destination (Join-Path $RunDir 'duty_vectors.txt')
 $sources += @(Join-Path $axRoot 'verification/motor_control/mapper_tb.sv')
 $top='mapper_tb'
}else{
 $sources += @(Join-Path $axRoot 'verification/motor_control/chain_tb.sv')
 $top='chain_tb'
}
# The full manifest can exceed cmd.exe's limit in a linked worktree.
$compileOptions=@('-sv')+$defines+@($sources | ForEach-Object {Quote-B2 ($_ -replace '\\','/')})
[IO.File]::WriteAllLines((Join-Path $RunDir 'xvlog.options'),$compileOptions,[Text.UTF8Encoding]::new($false))
$compile=Invoke-B2Tool 'xvlog' @('-f','xvlog.options') $RunDir
$debug=if($an706 -and $Suite -ne 'an706-e4'){'typical'}else{'off'}
$elaborate=Invoke-B2Tool 'xelab' (@(('work.'+$top),'-s','b2_interface','-debug',$debug,'-timescale','1ns/1ps')+$generics) $RunDir
$simArguments=@('b2_interface','-runall')
if($Suite -eq 'an706-e4' -and $E4ZeroReplay){$simArguments+=@('-testplusarg','E4_ZERO_REPLAY')}
if($E4Cancel){
 if($Suite -ne 'an706-e4' -or $env:E4_I_TRIP_Q24 -ne '25165824'){throw 'E4 cancellation requires the offline-only test profile'}
 $simArguments+=@('-testplusarg','E4_CANCEL')
}
if($BadAdoptionExpectation){$simArguments+=@('-testplusarg','BAD_ADOPT_EXPECTATION')}
if($Suite -in @('an706-chain','an706-reverse')){
 $waveform=(Join-Path $axRoot 'verification/experiment/an706_t4/waveform.tcl').Replace('\','/')
 $simArguments=@('b2_interface','-tclbatch',$waveform)
}
if($PwmMutation -ne 'none'){
 $diagnostic=if($PwmMutation -eq 'missing-phase'){
  'PWM_SCOREBOARD_MISMATCH mutation=1 tick=100 phase=100 leg=2 high_side=1 actual=0 expected=1'
 }else{
  'PWM_SCOREBOARD_MISMATCH mutation=2 tick=599 phase=599 leg=0 high_side=0 actual=1 expected=0'
 }
 try {
  $null=Invoke-B2Tool 'xsim' $simArguments $RunDir
 } catch {
  $log=Join-Path $RunDir 'xsim.console.log'
  if(!(Test-Path -LiteralPath $log) -or
      !(Select-String -LiteralPath $log -SimpleMatch ("Fatal: "+$diagnostic))){throw}
  Write-Output "PWM_MUTATION_DETECTED $PwmMutation $diagnostic"
  return
 }
 throw "PWM mutation escaped scoreboard: $PwmMutation"
}
$simulation=Invoke-B2Tool 'xsim' $simArguments $RunDir
$ax04bMarker=if($RealQep){'REAL_QEP'}else{'REALTIME_AXI|CHAIN'}
$marker=@($simulation -split '\r?\n' | Where-Object {$_ -match "^(MOTOR_(CHAIN|MAPPER|TIMING_RTL|PWM_CARRIER)_PASS|AX04B_(${ax04bMarker}) PASS|AN706_(E4|E3|CHAIN|CALIBRATION|CONTINUOUS|T11|MBDL4) PASS) "})
if($marker.Count -ne 1){throw 'New interface simulation did not produce its PASS marker'}
$summary=[ordered]@{status='PASS';scope='ADC_QEP_FOC_PWM';pass_marker=$marker[0];run_dir=$RunDir;board='NOT_RUN';old_pr24_b1_regression='NOT_RUN'}
if($Suite -eq 'pwm-carrier'){$summary.scope='AN706_PRODUCTION_PWM_INTERNAL_CARRIER'}
if($Suite -eq 'timing-preflight'){$summary.scope='TIMING_TESTBENCH_PREFLIGHT_NOT_SDF'}
if($Suite -eq 'ax04b-chain'){$summary.scope='AX04B_ADC_IRQ_AXI_FOC_PWM';$summary.mode=$Ax04bMode}
if($RealQep){$summary.scope='AX04B_REAL_ABZ_DYNAMIC';$summary.qep_debug=[bool]$QepDebug}
if($Suite -eq 'ax04b-axi'){$summary.scope='AX04B_ATOMIC_FEEDBACK_AND_REFERENCE'}
if($an706){$summary.scope='AN706_ADC_IRQ_AXI_FOC_PWM'}
if($Suite -eq 'an706-e4'){$summary.scope='E4_ADC_IRQ_AXI_FOC_PWM';$summary.zero_replay=[bool]$E4ZeroReplay}
if($E4Cancel){
 if($simulation -notmatch 'E4_CANCEL PASS queued=2 adopted=2 starts=0'){throw 'Missing E4 cancellation evidence'}
 $summary.scope='E4_END_BEFORE_PWM'
}
if($Suite -eq 'an706-e3'){$summary.scope="E3_$E3Profile"}
if($Suite -eq 'an706-mbdl4'){$summary.scope='MBDL4_CONTROL_DRIVE_ADC_QEP_FOC_PWM'}
if($Suite -eq 'an706-reverse'){$summary.scope='AN706_REVERSE_RAW_QEP_AND_CONTROL_ANGLE'}
if($Suite -eq 'an706-calibration'){$summary.scope='AN706_NO_POWER_1024_REAL_CADENCE_FRAMES'}
if($Suite -eq 'an706-continuous'){$summary.scope='AN706_512_CONSECUTIVE_INTERNAL_PWM_FRAMES'}
[IO.File]::WriteAllText((Join-Path $RunDir 'summary.json'),($summary|ConvertTo-Json -Depth 5),[Text.UTF8Encoding]::new($false))
Write-Output $marker[0]
Write-Output ('MOTOR_CONTROL_RTL_PASS '+(Join-Path $RunDir 'summary.json'))
