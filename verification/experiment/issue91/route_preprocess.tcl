# Compare the two AN706 preprocessing boundaries with the same 50 MHz clock.
if {$argc != 2} {error "usage: generated-an706-directory report-directory"}
set source [file normalize [lindex $argv 0]]
set out [file normalize [lindex $argv 1]]
if {[file exists $out]} {error "choose a new report directory"}
file mkdir $out
set packages [lsort [glob -nocomplain $source/*_pkg.sv]]
set modules [list]
foreach path [lsort [glob $source/*.sv]] {
    if {$path ni $packages} {lappend modules $path}
}
read_verilog -sv [concat $packages $modules]
set channel [open $out/clock.xdc w]
puts $channel {create_clock -name pl_clk -period 20.000 [get_ports clk]}
close $channel
read_xdc $out/clock.xdc
set_param general.maxThreads 4
synth_design -mode out_of_context -top AX03C_AN706_AN706_Preprocess -part xczu5ev-sfvc784-2-i
report_utilization -file $out/synth_utilization.rpt
opt_design
place_design
route_design
report_utilization -file $out/routed_utilization.rpt
report_timing_summary -delay_type min_max -file $out/timing_summary.rpt
report_route_status -file $out/route_status.rpt
