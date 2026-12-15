set src [file dirname [file normalize [info script]]]
set out [file normalize [lindex $argv 0]]
if {[file exists $out]} {error "new output dir required"}
create_project scope $out/project -part xczu5ev-sfvc784-2-i
set pwm $src/../motor_control/rtl/pwm
add_files -norecurse [list $pwm/pwm_timebase.sv $pwm/pwm_three_phase.sv $src/scope.sv $src/top.sv]
add_files -fileset constrs_1 $src/scope.xdc
create_ip -name clk_wiz -vendor xilinx.com -library ip -module_name scope_clk
set_property -dict {CONFIG.PRIM_SOURCE Differential_clock_capable_pin CONFIG.PRIM_IN_FREQ 200 CONFIG.CLKOUT1_REQUESTED_OUT_FREQ 100 CONFIG.USE_RESET false CONFIG.USE_LOCKED true} [get_ips scope_clk]
create_ip -name vio -vendor xilinx.com -library ip -module_name scope_vio
set_property -dict {CONFIG.C_NUM_PROBE_IN 1 CONFIG.C_NUM_PROBE_OUT 1 CONFIG.C_PROBE_IN0_WIDTH 1 CONFIG.C_PROBE_OUT0_WIDTH 4 CONFIG.C_PROBE_OUT0_INIT_VAL 0x0} [get_ips scope_vio]
set_property top pwm_test_top [current_fileset]
update_compile_order -fileset sources_1
launch_runs synth_1 -jobs 1
wait_on_run synth_1
launch_runs impl_1 -to_step write_bitstream -jobs 4
wait_on_run impl_1
if {![string match {*write_bitstream Complete*} [get_property STATUS [get_runs impl_1]]]} {error "implementation failed"}
open_run impl_1
foreach {port pin} {hi[0] B10 lo[0] C11 hi[1] F10 lo[1] G11 hi[2] C12 lo[2] D12 relcon A11 encon A12 f_reset_n F11 pwm_en A14 ctrl_en B14} {
 if {[get_property PACKAGE_PIN [get_ports $port]] ne $pin || [get_property IOSTANDARD [get_ports $port]] ne "LVCMOS33"} {error "Wrong pin $port"}
}
report_timing_summary -delay_type min_max -file $out/sta.rpt
report_io -file $out/io.rpt
report_drc -file $out/drc.rpt
foreach d {min max} {
 set s [get_property SLACK [get_timing_paths -delay_type $d -max_paths 1]]
 if {$s eq "" || $s<0} {error "timing failed"}
 puts "SCOPE $d $s"
}
write_debug_probes $out/PWM_TEST.ltx
file copy [get_property DIRECTORY [get_runs impl_1]]/pwm_test_top.bit $out/PWM_TEST.bit
write_hw_platform -fixed -include_bit -file $out/PWM_TEST.xsa
puts SCOPE_BUILD_PASS
