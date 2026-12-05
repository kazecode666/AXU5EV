# Launch in a fresh output directory. Modes: lint, synth.
if {$argc != 1 || [lindex $argv 0] ni {lint synth}} {
    error "usage: check_capture.tcl -tclargs lint|synth"
}
set src [file normalize [file join [file dirname [info script]] ../../../hardware/axu5ev/an706]]
set part xczu5ev-sfvc784-2-i
read_verilog -sv [file join $src rtl an706_capture.sv]
if {[lindex $argv 0] eq "lint"} {
    set_param synth.elaboration.rodinMoreOptions {rt::set_parameter linterCsvFile true}
    synth_design -top an706_capture -part $part -lint -file capture_lint.csv
} else {
    synth_design -top an706_capture -part $part
    create_clock -name an706_clk50 -period 20.000 [get_ports clk_i]
    read_xdc [file join $src an706_j15.xdc]
    read_xdc -unmanaged [file join $src an706_timing.xdc]
    set capture_regs [get_cells -hier -filter {NAME =~ *capture_db_q_reg* || NAME =~ *capture_first_q_reg*}]
    report_utilization -file capture_utilization.rpt
    foreach delay {min max} {
        report_timing -from [get_ports {adc_db_i[*] adc_first_i}] -to $capture_regs \
            -delay_type $delay -max_paths 4 -file capture_bus_${delay}.rpt
    }
    report_timing_summary -report_unconstrained -file capture_timing.rpt
    report_exceptions -file capture_exceptions.rpt
    report_cdc -details -file capture_cdc.rpt
    write_checkpoint capture_synth.dcp
}
