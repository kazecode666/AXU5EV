# T4 离线布线、时序与约束证据。停止在布线报告。
proc mc_an706_route {out} {
    open_project $out/project/ax02a_ps.xpr
    set synth [current_run -synthesis]
    set impl [current_run -implementation]
    set_param general.maxThreads 4
    launch_runs $synth -jobs 2
    wait_on_run $synth
    if {![string match {*Complete*} [get_property STATUS $synth]]} {error "AN706 synthesis failed"}
    launch_runs $impl -to_step route_design -jobs 2
    wait_on_run $impl
    if {![string match {*Complete*} [get_property STATUS $impl]]} {error "AN706 route failed"}
    open_run $impl
    set reports $out/reports
    file mkdir $reports
    report_timing_summary -delay_type min_max -report_unconstrained -file $reports/timing_summary.rpt
    report_route_status -file $reports/route_status.rpt
    report_exceptions -file $reports/exceptions.rpt
    report_cdc -details -file $reports/cdc.rpt
    report_drc -file $reports/drc.rpt
    report_utilization -file $reports/utilization.rpt
    report_io -file $reports/io.rpt
    set data [get_ports {adc_db_i[*] adc_first_i}]
    set capture_regs [get_cells -hier -filter {NAME =~ *capture_db_q_reg* || NAME =~ *capture_first_q_reg*}]
    if {[llength $data] != 17 || [llength $capture_regs] != 17} {error "AN706 capture pin binding mismatch"}
    set controls [get_ports {adc_rd_n_o adc_cs_n_o adc_convst_o adc_reset_o}]
    foreach delay {min max} {
        report_timing -from $data -to $capture_regs -delay_type $delay -max_paths 17 -file $reports/adc_input_$delay.rpt
        report_timing -to $controls -delay_type $delay -max_paths 4 -file $reports/adc_output_$delay.rpt
    }
    set prep [get_cells -hier -filter {NAME =~ *preprocess*u_Scale_Channels* && IS_SEQUENTIAL == 1}]
    if {[llength $prep] == 0} {error "AN706 preprocess register hierarchy missing"}
    report_timing -from $prep -delay_type min_max -max_paths 20 -file $reports/preprocess_paths.rpt
    set setup [get_property SLACK [get_timing_paths -delay_type max -max_paths 1]]
    set hold [get_property SLACK [get_timing_paths -delay_type min -max_paths 1]]
    puts "AN706_ROUTE_COMPLETE setup_slack_ns=$setup hold_slack_ns=$hold"
    close_project
}
