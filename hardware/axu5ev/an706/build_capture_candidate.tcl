# Offline ZynqMP/ILA acquisition candidate. No R5 control path or board commands.
# vivado -mode batch -source ... -tclargs <new-output-dir> <vendor-bd>
if {$argc != 2} {error "expected new-output-dir vendor-bd"}
set capture_dir [file dirname [file normalize [info script]]]
set out [file normalize [lindex $argv 0]]
set vendor [file normalize [lindex $argv 1]]
set mc_dir [file normalize $capture_dir/../motor_control]
source $mc_dir/bd/adc.tcl
source $mc_dir/an706_route.tcl

set argv [list xczu5ev-sfvc784-2-i $out $vendor]
set argc [llength $argv]
source $capture_dir/../ax02a_ps_minimal.tcl
open_project $out/project/ax02a_ps.xpr
set bd [get_files */design_1.bd]
open_bd_design $bd
set ps [get_bd_cells zynq_ultra_ps_e_0]
set_property -dict {
    CONFIG.PSU__FPGA_PL0_ENABLE 1
    CONFIG.PSU__USE__FABRIC__RST 1
    CONFIG.PSU__NUM_FABRIC_RESETS 1
    CONFIG.PSU__CRL_APB__PL0_REF_CTRL__SRCSEL IOPLL
    CONFIG.PSU__CRL_APB__PL0_REF_CTRL__FREQMHZ 50
} $ps

add_files -norecurse [list $capture_dir/rtl/an706_capture.sv $capture_dir/rtl/an706_capture_test.v]
update_compile_order -fileset sources_1
update_ip_catalog -update_module_ref
create_bd_cell -type module -reference an706_capture_test capture_0
set j16 {j16_pwm_h_o j16_pwm_l_o j16_pwm_enable_o j16_relcon_o j16_encon_o j16_f_reset_n_o j16_ctrl_enable_o}
foreach signal [concat {adc_db_i adc_first_i adc_busy_i adc_convst_o adc_cs_n_o adc_rd_n_o adc_reset_o adc_os_o} $j16] {
    mc_external_pin capture_0/$signal $signal
}

create_bd_cell -type ip -vlnv xilinx.com:ip:proc_sys_reset reset_pl0
set_property CONFIG.C_AUX_RESET_HIGH 0 [get_bd_cells reset_pl0]
foreach {name value} {zero 0 one 1} {
    create_bd_cell -type ip -vlnv xilinx.com:ip:xlconstant $name
    set_property CONFIG.CONST_VAL $value [get_bd_cells $name]
}
connect_bd_net [get_bd_pins $ps/pl_resetn0] [get_bd_pins reset_pl0/ext_reset_in]
connect_bd_net [get_bd_pins zero/dout] [get_bd_pins reset_pl0/mb_debug_sys_rst]
connect_bd_net [get_bd_pins one/dout] [get_bd_pins reset_pl0/dcm_locked] [get_bd_pins reset_pl0/aux_reset_in]
connect_bd_net [get_bd_pins reset_pl0/peripheral_reset] [get_bd_pins capture_0/reset_i]

# One native ILA. The bus word and FIRSTDATA are sampled inside the receiver.
create_bd_cell -type ip -vlnv xilinx.com:ip:ila capture_ila
set_property -dict {
    CONFIG.C_MONITOR_TYPE Native CONFIG.C_NUM_OF_PROBES 4
    CONFIG.C_DATA_DEPTH 2048 CONFIG.C_EN_STRG_QUAL 1 CONFIG.C_PROBE0_WIDTH 32
    CONFIG.C_PROBE1_WIDTH 96 CONFIG.C_PROBE2_WIDTH 128 CONFIG.C_PROBE3_WIDTH 128
} [get_bd_cells capture_ila]
connect_bd_net [get_bd_pins $ps/pl_clk0] [get_bd_pins reset_pl0/slowest_sync_clk] \
    [get_bd_pins capture_0/clk_i] [get_bd_pins capture_ila/clk]
foreach {index signal} {0 acquisition_o 1 frame_identity_o 2 frame_words_o 3 counters_o} {
    connect_bd_net [get_bd_pins capture_0/$signal] [get_bd_pins capture_ila/probe$index]
}
validate_bd_design
if {[get_property CONFIG.C_EXT_RESET_HIGH [get_bd_cells reset_pl0]] != 0} {
    error "expected active-low PS fabric reset"
}
set capture_clock_hz [get_property CONFIG.FREQ_HZ [get_bd_pins $ps/pl_clk0]]
if {$capture_clock_hz ni {49999500 50000000}} {error "capture clock must use the 50 MHz preset: $capture_clock_hz"}
set clock_receipt [open $out/capture_clock_hz.txt w]
puts $clock_receipt $capture_clock_hz
close $clock_receipt
save_bd_design
generate_target all $bd
add_files -norecurse [make_wrapper -files $bd -top]
set_property top design_1_wrapper [current_fileset]
update_compile_order -fileset sources_1

# Take only the driven J16 locations from the already audited production XDC.
set src [open $mc_dir/constraints/j16_ax04b_real.xdc]
set pins [open $out/j16_outputs.xdc w]
set count 0
foreach line [split [read $src] "\n"] {
    if {[regexp {^set_property -dict \{PACKAGE_PIN [A-Z0-9]+ IOSTANDARD LVCMOS33\} \[get_ports \{(j16_\w+_o)(\[[0-2]\])?\}\]$} $line -> pin index]
        && $pin in $j16} {
        puts $pins $line
        incr count
    }
}
close $src
puts $pins {set_property SLEW SLOW [get_ports j16_*_o*]}
puts $pins {set_property DRIVE 8 [get_ports j16_*_o*]}
close $pins
if {$count != 11} {error "expected eleven J16 output pin bindings, got $count"}
add_files -fileset constrs_1 [list $capture_dir/an706_j15.xdc $out/j16_outputs.xdc $capture_dir/an706_timing.xdc]
set xdc [get_files $capture_dir/an706_timing.xdc]
set_property USED_IN_SYNTHESIS false $xdc
set_property PROCESSING_ORDER LATE $xdc

set synth [current_run -synthesis]
set impl [current_run -implementation]
set_param general.maxThreads 4
launch_runs $synth -jobs 2
wait_on_run $synth
if {![string match {*Complete*} [get_property STATUS $synth]]} {error "capture synthesis failed"}
launch_runs $impl -to_step route_design -jobs 2
wait_on_run $impl
if {![string match {*Complete*} [get_property STATUS $impl]]} {error "capture implementation failed"}
open_run $impl
set reports $out/reports
file mkdir $reports
report_timing_summary -delay_type min_max -report_unconstrained -file $reports/timing_summary.rpt
report_drc -file $reports/drc.rpt
report_cdc -details -file $reports/cdc.rpt
report_utilization -file $reports/utilization.rpt
report_bus_skew -file $reports/bus_skew.rpt
report_route_status -file $reports/route_status.rpt
report_io -file $reports/io.rpt
report_clocks -file $reports/clocks.rpt
report_exceptions -file $reports/exceptions.rpt
report_methodology -file $reports/methodology.rpt
mc_an706_critical_paths $reports
mc_an706_audit_hard_inhibit $reports 1
foreach delay {max min} {
    set slack [get_property SLACK [get_timing_paths -delay_type $delay -max_paths 1]]
    if {$slack eq "" || $slack < 0} {error "capture candidate fails $delay timing: $slack"}
    report_timing -from [get_ports {adc_db_i[*] adc_first_i}] -delay_type $delay -max_paths 17 \
        -file $reports/adc_input_$delay.rpt
}
write_debug_probes $out/an706_capture.ltx
close_design
launch_runs $impl -to_step write_bitstream -jobs 2
wait_on_run $impl
if {![string match {*write_bitstream Complete*} [get_property STATUS $impl]]} {error "capture bitstream failed"}
open_run $impl
file copy [get_property DIRECTORY $impl]/design_1_wrapper.bit $out/an706_capture.bit
write_hw_platform -fixed -include_bit -file $out/an706_capture.xsa
puts "AN706_CAPTURE_CANDIDATE_PASS $out/an706_capture.xsa"
close_project
