# Source only after the operator has selected the already programmed device.
# Does not connect to hardware, program a device or start a test on source.
namespace eval ::scope93 {
 variable busy 0
 variable cancel 0
 proc send {word} {
  set v [get_hw_vios -quiet -of_objects [current_hw_device] -filter {CELL_NAME =~ *scope_ui}]
  if {[llength $v]!=1} {error "Select exactly one PWM_TEST scope_ui"}
  set p [get_hw_probes -quiet -of_objects $v -filter {NAME =~ *scope_command*}]
  if {[llength $p]!=1} {error "Check PWM_TEST.ltx and scope_command"}
  set_property OUTPUT_VALUE_RADIX HEX $p
  set_property OUTPUT_VALUE [format %X $word] $p
  commit_hw_vio $p
 }
 proc stop {} {
  variable cancel
  set cancel 1
  send 0
 }
 proc run {mode seconds confirmation} {
  variable busy
  variable cancel
  if {$busy || $mode ni {equal split rotating} || ![string is integer -strict $seconds] ||
      $seconds<1 || $seconds>120 || $confirmation ne "J16_ONLY"} {
   error "run equal|split|rotating 1..120 J16_ONLY"
  }
  set busy 1
  set cancel 0
  set rc [catch {
   send 0
   set word [dict get {equal 5 split 6 rotating 7} $mode]
   set end [expr {[clock milliseconds]+1000*$seconds}]
   while {!$cancel && [clock milliseconds]<$end} {
    send $word
    set word [expr {$word ^ 8}]
    after 100
    update
   }
  } msg]
  set busy 0
  stop
  if {$rc} {error $msg}
 }
}
