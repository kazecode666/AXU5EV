# T4 路由复现和 T6 无功率交付共用实现策略。
proc mc_an706_route {out {export_candidate 0}} {
    open_project $out/project/ax02a_ps.xpr
    if {$export_candidate} {
        if {![mc_foc_observation]} {error "AN706 GEM3 candidate requires schema 2 observations"}
        open_bd_design [get_files */design_1.bd]
        mc_ax04b_check_ila
        close_bd_design [current_bd_design]
    }
    set synth [current_run -synthesis]
    set impl [current_run -implementation]
    file mkdir $out/reports
    set selected [open $out/reports/synthesis_sources.txt w]
    foreach path [get_files -compile_order sources -used_in synthesis] {puts $selected $path}
    close $selected
    set_property STEPS.PLACE_DESIGN.ARGS.DIRECTIVE Default $impl
    set_property STEPS.PHYS_OPT_DESIGN.IS_ENABLED true $impl
    set_property STEPS.PHYS_OPT_DESIGN.ARGS.DIRECTIVE Explore $impl
    set_param general.maxThreads 4
    launch_runs $synth -jobs 2
    wait_on_run $synth
    if {![string match {*Complete*} [get_property STATUS $synth]]} {error "AN706 synthesis failed"}
    launch_runs $impl -to_step route_design -jobs 2
    wait_on_run $impl
    if {![string match {*Complete*} [get_property STATUS $impl]]} {error "AN706 route failed"}
    open_run $impl
    mc_an706_report $out
    if {$export_candidate} {mc_an706_export $out $impl}
    close_project
}

proc mc_an706_export {out impl} {
    foreach delay {max min} {
        set slack [get_property SLACK [get_timing_paths -delay_type $delay -max_paths 1]]
        if {$slack eq "" || $slack < 0} {error "AN706 candidate fails $delay timing: $slack"}
    }
    mc_ax04b_verify_real_io $out
    report_methodology -file $out/reports/methodology.rpt
    report_clocks -file $out/reports/clocks.rpt
    write_debug_probes $out/ax04b_an706.ltx
    close_design
    launch_runs $impl -to_step write_bitstream -jobs 2
    wait_on_run $impl
    if {![string match {*write_bitstream Complete*} [get_property STATUS $impl]]} {
        error "AN706 bitstream failed: [get_property STATUS $impl]"
    }
    open_run $impl
    file copy [get_property DIRECTORY $impl]/design_1_wrapper.bit $out/ax04b_an706.bit
    write_hw_platform -fixed -include_bit -file $out/ax04b_an706.xsa
    puts "AN706_COMPLETE_CANDIDATE_PASS $out/ax04b_an706.xsa"
}

proc mc_an706_report {out} {
    set reports $out/reports
    file mkdir $reports
    report_timing_summary -delay_type min_max -report_unconstrained -file $reports/timing_summary.rpt
    report_route_status -file $reports/route_status.rpt
    report_exceptions -file $reports/exceptions.rpt
    report_cdc -details -file $reports/cdc.rpt
    report_bus_skew -file $reports/bus_skew.rpt
    report_drc -file $reports/drc.rpt
    report_utilization -file $reports/utilization.rpt
    report_io -file $reports/io.rpt
    mc_an706_critical_paths $reports
    set data [get_ports {adc_db_i[*] adc_first_i}]
    set capture_regs [get_cells -hier -filter {NAME =~ *capture_db_q_reg* || NAME =~ *capture_first_q_reg*}]
    set capture_clk [get_clocks -of_objects [get_pins -of_objects $capture_regs -filter {REF_PIN_NAME == C}]]
    set controls [get_ports {adc_rd_n_o adc_cs_n_o adc_convst_o adc_reset_o}]
    set busy [get_cells -hier -filter {NAME =~ *busy_meta_q_reg}]
    set qep [get_cells -hier -filter {NAME =~ *encoder.receiver/sync1_reg* && ASYNC_REG == TRUE}]
    set fault_diag [get_cells -hier -filter {
        (NAME =~ *erri_diag_sync_reg?0? || NAME =~ *erru_diag_sync_reg?0?) && ASYNC_REG == TRUE}]
    puts "AN706_TIMING_BINDINGS clock=$capture_clk bus=[llength $data] capture=[llength $capture_regs] outputs=[llength $controls] busy=[llength $busy] qep=[llength $qep] fault_diag=[llength $fault_diag]"
    if {[llength $data] != 17 || [llength $capture_regs] != 17 || [llength $capture_clk] != 1 ||
        [llength $controls] != 4 || [llength $busy] != 1 || [llength $qep] != 3 || [llength $fault_diag] != 2} {
        error "AN706 timing port/register binding mismatch"
    }
    foreach delay {min max} {
        report_timing -from $data -to $capture_regs -delay_type $delay -max_paths 17 -file $reports/adc_input_$delay.rpt
        report_timing -to $controls -delay_type $delay -max_paths 4 -file $reports/adc_output_$delay.rpt
    }
    set prep [get_cells -hier -filter {NAME =~ *preprocess*u_Scale_Channels* && IS_SEQUENTIAL == 1}]
    if {[llength $prep] == 0} {error "AN706 preprocess register hierarchy missing"}
    foreach delay {min max} {
        report_timing -from $prep -delay_type $delay -max_paths 20 -file $reports/preprocess_$delay.rpt
    }
    # The multiplier can be absorbed into DSP48 pipeline registers by synthesis.
    set product [get_cells -hier -filter {
        NAME =~ *preprocess*u_Scale_Channels*product_reg* ||
        NAME =~ *preprocess*u_Scale_Channels*Product_B_s64*reg*}]
    if {[llength $product] == 0} {error "AN706 preprocess product register hierarchy missing"}
    report_timing -to $product -delay_type max -max_paths 10 -file $reports/preprocess_product_setup.rpt
    mc_an706_audit_veto $reports
    set setup [get_property SLACK [get_timing_paths -delay_type max -max_paths 1]]
    set hold [get_property SLACK [get_timing_paths -delay_type min -max_paths 1]]
    puts "AN706_ROUTE_COMPLETE setup_slack_ns=$setup hold_slack_ns=$hold"
}

proc mc_an706_audit_veto {reports} {
    set commands [get_cells -hier -filter {NAME =~ */addr_control_q_reg* || NAME =~ */addr_io_q_reg* ||
        NAME =~ */data_stop_q_reg* || NAME =~ */data_zero_q_reg*}]
    if {[info exists ::env(MC_E3)] && $::env(MC_E3) != 0} {
        # With seven PWM outputs physically tied low, synthesis can remove
        # the unused PWM mailbox. Check STOP to the actual E3 action flops.
        set actions [get_cells -hier -filter {NAME =~ *ax04b_realtime_0*e3*active_reg* && IS_SEQUENTIAL == 1}]
        if {![llength $commands] || ![llength $actions]} {error "E3 STOP endpoints missing"}
        set paths [get_timing_paths -from $commands -to $actions -max_paths 12]
        if {![llength $paths]} {error "E3 STOP path missing"}
        report_timing -from $commands -to $actions -max_paths 12 -input_pins -file $reports/e3_stop.rpt
        mc_e3_outputs $reports $::env(MC_E3)
        return
    }
    if {[info exists ::env(MC_E4)] && $::env(MC_E4) == 1 && $::env(MC_TRIP) == 0} {
        # The power path is pruned. Check all eleven actual output drivers.
        mc_e3_outputs $reports 4
        return
    }
    set release [get_cells -hier -filter {NAME =~ */auto_release_reg*}]
    set clear [get_pins -of_objects $release -filter {REF_PIN_NAME == CLR}]
    if {[llength $commands] == 0 || [llength $clear] == 0} {error "AN706 revoke timing endpoints missing"}
    report_timing -from $commands -to $clear -delay_type max -max_paths 4 -nworst 1 -input_pins \
        -file $reports/ps_revoke_recovery.rpt

    if {[info exists ::env(MC_MBDL4)] && $::env(MC_MBDL4)==1} {
        set fd [open $reports/mbdl4_drivers.txt w]
        set ports [get_ports {j16_pwm_h_o[*] j16_pwm_l_o[*] j16_pwm_enable_o j16_relcon_o j16_encon_o j16_f_reset_n_o j16_ctrl_enable_o}]
        if {[llength $ports]!=11} {error "Missing MBDL4 pins"}
        foreach p $ports {
            set ob [get_cells -of_objects [get_nets -of_objects $p] -filter {REF_NAME =~ OBUF*}]
            set net [get_nets -segments -of_objects [get_pins -of_objects $ob -filter {REF_PIN_NAME == I}]]
            # Hierarchical output pins also appear on the routed segments.
            set src [get_cells -of_objects [get_pins -of_objects $net -filter {DIRECTION == OUT}] -filter {IS_PRIMITIVE == 1}]
            if {[llength $src]!=1 || [get_property REF_NAME $src] in {GND VCC}} {error "Invalid physical output $p: $src"}
            puts $fd "$p [get_property PACKAGE_PIN $p] [get_property REF_NAME $src] $src"
        }
        close $fd
    } else {
        mc_an706_audit_hard_inhibit $reports
    }
    puts "AN706_R1_ROUTED_VETO_AUDIT_PASS"
}

# Inspect actual routed primitives. Dynamic outputs are limited by profile.
proc mc_e3_outputs {reports profile} {
    set filename [expr {$profile == 4 ? "e4_outputs.txt" : "e3_outputs.txt"}]
    set fd [open $reports/$filename w]
    set selected [lindex {none j16_relcon_o j16_encon_o none} $profile]
    set ports [get_ports {j16_pwm_h_o[*] j16_pwm_l_o[*] j16_pwm_enable_o j16_ctrl_enable_o j16_relcon_o j16_encon_o j16_f_reset_n_o}]
    if {[llength $ports] != 11} {error "E3 port count"}
    foreach p $ports {
        set ob [get_cells -of_objects [get_nets -of_objects $p] -filter {REF_NAME =~ OBUF*}]
        set net [get_nets -segments -of_objects [get_pins -of_objects $ob -filter {REF_PIN_NAME == I}]]
        set src [get_cells -of_objects [get_pins -of_objects $net -filter {DIRECTION == OUT}] -filter {IS_PRIMITIVE == 1}]
        if {[llength $src] != 1} {error "E3 $p ambiguous source: $src"}
        set kind [get_property REF_NAME $src]
        set dynamic [expr {$p eq $selected || $p eq "j16_ctrl_enable_o" ||
            ($profile == 4 && $p eq "j16_f_reset_n_o") || ($profile == 3 && $p in {j16_relcon_o j16_encon_o j16_f_reset_n_o})}]
        set expected [expr {$p eq "j16_f_reset_n_o" ? "VCC" : "GND"}]
        puts $fd "$p [get_property PACKAGE_PIN $p] [get_property IOSTANDARD $p] $kind $src"
        if {($dynamic && $kind in {GND VCC}) || (!$dynamic && $kind ne $expected) ||
            [get_property DRIVE $p] != 8 || [get_property SLEW $p] ne "SLOW" ||
            [get_property IOSTANDARD $p] ne "LVCMOS33"} {error "E3 $p invalid: $src"}
    }
    close $fd
    puts "[expr {$profile == 4 ? "E4" : "E3"}]_ROUTED_OUTPUT_PASS $profile"
}

proc mc_an706_audit_hard_inhibit {reports {capture_only 0}} {
    set outputs {{j16_pwm_h_o[*]} 3 GND {j16_pwm_l_o[*]} 3 GND
        j16_pwm_enable_o 1 GND j16_relcon_o 1 GND j16_encon_o 1 GND j16_f_reset_n_o 1 VCC}
    if {$capture_only} {lappend outputs j16_ctrl_enable_o 1 GND}
    set checks [open $reports/power_hard_inhibit.txt w]
    puts $checks "Post-route OBUF input drivers"
    foreach {pattern count expected} $outputs {
        set ports [get_ports $pattern]
        if {[llength $ports] != $count} {error "AN706 invalid port count for $pattern"}
        foreach port $ports {
            set drivers [get_pins -of_objects [get_nets -of_objects $port] -filter {DIRECTION == OUT}]
            set buffer [get_cells -of_objects $drivers -filter {REF_NAME =~ OBUF*}]
            set data_pin [get_pins -of_objects $buffer -filter {REF_PIN_NAME == I}]
            set data_net [get_nets -segments -of_objects $data_pin]
            set data_drivers [get_pins -of_objects $data_net -filter {DIRECTION == OUT}]
            set constants [get_cells -of_objects $data_drivers -filter {REF_NAME == GND || REF_NAME == VCC}]
            set actual [lsort -unique [get_property REF_NAME $constants]]
            puts $checks "$port $actual $data_net"
            if {$actual ne $expected} {error "AN706 $port expected $expected but found $actual"}
        }
    }
    close $checks
}

proc mc_an706_critical_paths {reports} {
    file mkdir $reports
    # One worst path per endpoint. Keep per-group and related-domain paths visible.
    report_timing -delay_type max -max_paths 30 -nworst 1 -sort_by slack -input_pins -file $reports/global_setup.rpt
    report_timing -delay_type min -max_paths 10 -nworst 1 -sort_by slack -input_pins -file $reports/global_hold.rpt
    report_timing -delay_type min_max -max_paths 2 -nworst 1 -sort_by group -input_pins -file $reports/path_groups.rpt
    report_clock_interaction -file $reports/clock_interaction.rpt
    report_high_fanout_nets -max_nets 30 -timing -file $reports/high_fanout.rpt
    check_timing -verbose -file $reports/check_timing.rpt
}
