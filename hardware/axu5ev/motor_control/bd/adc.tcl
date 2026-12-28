# Existing PS/AXI/ADC/ILA wiring, unchanged by source consolidation.
proc mc_sources {root kind} {
    set sources [list]
    set alternate [expr {$kind eq "an706" && [info exists ::env(MC_AN706_PREPROCESS_LIST)]}]
    if {$alternate} {
        set list_path [file normalize $::env(MC_AN706_PREPROCESS_LIST)]
        set candidate [open $list_path r]
        set entries [split [string trim [read $candidate]] "\n"]
        close $candidate
        foreach entry $entries {
            lassign [split [string trim $entry] |] label path
            if {$label ne "generated" || [file extension $path] ne ".sv"} {
                error "Expected an AN706-only generated_sources.list: $entry"
            }
            lappend sources [file normalize [file join $root $path]]
        }
    }
    set f [open $root/hardware/axu5ev/motor_control/sources.list r]
    foreach line [split [read $f] "\n"] {
        set fields [split [string trim $line] |]
        if {[lindex $fields 0] eq $kind} {
            set relative [lindex $fields 1]
            if {$alternate && [string match generated/* $relative]} {continue}
            if {$kind eq "experiment" && [mc_foc_observation] &&
                [file tail $relative] in {AX04_FOC_FOC_DUT.sv AX04_FOC_Id.sv AX04_FOC_dq_voltage_limiter.sv}} {
                set relative [string map {
                    generated/experiment/ax04_01/pl/AXU5EV_Experiment_FOC/
                    generated/experiment/ax05a_03/pl/AXU5EV_Experiment_FOC/
                } $relative]
            }
            if {$kind eq "experiment" && [info exists ::env(MC_MBDL4)] && $::env(MC_MBDL4)==1 &&
                [string match AX04_FOC_* [file tail $relative]]} {
                set relative [file join $::env(MC_FOC_DIR) [file tail $relative]]
            }
            lappend sources [file normalize [file join $root $relative]]
        }
    }
    close $f
    return $sources
}
proc mc_foc_observation {} {
    return [expr {[info exists ::env(MC_AX05A)] && $::env(MC_AX05A) eq "1"}]
}
proc mc_qep_debug {} {
    return [expr {[info exists ::env(MC_QEP_DEBUG)] && $::env(MC_QEP_DEBUG) eq "1"}]
}
proc mc_hdl_sources {root with_auto {profile ""}} {
    # Register declarations and their consumers together, packages first.
    # Splitting registration can leave module-reference discovery incomplete.
    if {$profile ne ""} {
        if {$profile eq "AN706"} {
            return [concat [mc_sources $root experiment] [mc_sources $root an706] [mc_sources $root handwritten]]
        }
        return [concat [mc_sources $root experiment] [mc_sources $root handwritten]]
    }
    set files [mc_sources $root generated]
    if {$with_auto} {set files [concat $files [mc_sources $root generated_foc]]}
    return [concat $files [mc_sources $root handwritten]]
}
proc mc_external_pin {pin external_name} {
    set before [get_bd_ports -quiet]
    make_bd_pins_external [get_bd_pins $pin]
    set added [list]
    foreach port [get_bd_ports -quiet] {
        if {$port ni $before} {lappend added $port}
    }
    if {[llength $added] != 1} {error "Cannot identify external port for $pin"}
    set_property name $external_name $added
}
proc mc_integrate {root out} {
    open_project $out/project/ax02a_ps.xpr
    open_bd_design [get_files */design_1.bd]
    set ps [get_bd_cells zynq_ultra_ps_e_0]
    set_property -dict [list CONFIG.PSU__USE__M_AXI_GP2 1 CONFIG.PSU__USE__FABRIC__RST 1 \
        CONFIG.PSU__FPGA_PL0_ENABLE 1 CONFIG.PSU__CRL_APB__PL0_REF_CTRL__SRCSEL IOPLL \
        CONFIG.PSU__CRL_APB__PL0_REF_CTRL__FREQMHZ 50] $ps
    set_property CONFIG.PSU__NUM_FABRIC_RESETS 1 $ps
    set profile [expr {[info exists ::env(MC_AX04B)] ? $::env(MC_AX04B) : ""}]
    if {$profile ni {"" SELFTEST REAL AN706}} {error "Unknown AX04B build profile: $profile"}
    if {$profile ne ""} {
        set_property CONFIG.PSU__USE__IRQ0 1 $ps
        set defines {AX04B_EXPERIMENT}
        if {[mc_foc_observation]} {lappend defines AX05A_FOC_OBSERVATION}
        if {[mc_qep_debug]} {lappend defines AX04B_QEP_DEBUG}
        if {[info exists ::env(MC_MBDL4)] && $::env(MC_MBDL4)==1} {
            foreach key {MC_ID MC_IQ MC_HASH} {
                if {![string is integer -strict $::env($key)]} {error "Invalid $key"}
                lappend defines "$key=$::env($key)"
            }
        }
        if {[info exists ::env(MC_E4)] && $::env(MC_E4) == 1} {
            if {$profile ne "AN706" || $::env(MC_MBDL4) != 1 || $::env(MC_E3) != 0 ||
                ![string is integer -strict $::env(MC_TRIP)] ||
                $::env(MC_TRIP) <= 21810381 || $::env(MC_TRIP) > 33554432} {error "Invalid E4 profile"}
            if {![string is integer -strict $::env(MC_U_Q24)] ||
                $::env(MC_U_Q24) <= 0 || $::env(MC_U_Q24) > 2147483647} {error "Invalid E4 CH5 slope"}
            lappend defines E4_CONTROL "E4_U_Q24=$::env(MC_U_Q24)" "E4_I_TRIP_Q24=$::env(MC_TRIP)"
        }
        set_property verilog_define $defines [get_filesets sources_1]
    }
    set with_auto [expr {[info exists ::env(MC_AUTO)] && $::env(MC_AUTO)==1}]
    add_files -norecurse [mc_hdl_sources $root $with_auto $profile]
    set t11 [expr {$profile eq "AN706" && [info exists ::env(MC_T11)] && $::env(MC_T11)==1}]
    set physical [expr {$profile eq "AN706" && [info exists ::env(MC_MBDL4)] && $::env(MC_MBDL4)==1}]
    set e3 [expr {[info exists ::env(MC_E3)] ? $::env(MC_E3) : 0}]
    if {$e3 ni {0 1 2 3} || ($e3 && !$physical)} {error "Invalid E3 profile"}
    if {$physical && ($t11 || ![info exists ::env(MC_AN706_PREPROCESS_LIST)])} {error "Use independent MBDL4 build and T10"}
    if {$t11} {add_files -norecurse $root/hardware/axu5ev/motor_control/rtl/top/t11_sequence.sv}
    update_compile_order -fileset sources_1
    update_ip_catalog -update_module_ref
    set observer [expr {$profile eq "AN706" ? "ax03c_an706_observer" : "ax03b3_adc_observer"}]
    create_bd_cell -type module -reference $observer adc_observer_0
    if {$t11} {set_property CONFIG.T11_PREVIEW 1 [get_bd_cells adc_observer_0]}
    if {$profile ne "AN706" && [info exists ::env(AX03B3_TEST)]} {set_property CONFIG.TEST_INPUT $::env(AX03B3_TEST) [get_bd_cells adc_observer_0]}
    set with_encoder [expr {[info exists ::env(MC_ENCODER)] && $::env(MC_ENCODER)==1}]
    if {$with_encoder && $profile ne "AN706"} {
        set_property -dict [list CONFIG.ENCODER_FEEDBACK 1 CONFIG.TEST_ABZ 1] [get_bd_cells adc_observer_0]
    }
    if {$with_auto && $profile ne "AN706"} {set_property CONFIG.AUTO_CONTROL 1 [get_bd_cells adc_observer_0]}
    if {$profile ne ""} {
        if {!$with_auto || !$with_encoder} {error "AX04B requires the encoder and generated FOC"}
        set selftest [expr {$profile eq "SELFTEST"}]
        if {$profile ne "AN706"} {
            set_property -dict [list CONFIG.AX04B 1 CONFIG.TEST_INPUT $selftest CONFIG.TEST_ABZ $selftest] [get_bd_cells adc_observer_0]
        }
        create_bd_cell -type module -reference ax04b_realtime_axi ax04b_realtime_0
        set_property CONFIG.SELFTEST $selftest [get_bd_cells ax04b_realtime_0]
        if {$profile eq "AN706"} {
            set_property CONFIG.AN706_PROFILE 1 [get_bd_cells ax04b_realtime_0]
            if {$physical} {
                foreach cell {adc_observer_0 ax04b_realtime_0} {
                    # Keep the observer in the isolated (no reset, no PWM)
                    # configuration even when using the E2 parameter ABI.
                    if {$e3 && $cell eq "adc_observer_0"} {continue}
                    set_property CONFIG.MBDL4 1 [get_bd_cells $cell]
                }
                if {[info exists ::env(MC_E4)] && $::env(MC_E4) == 1} {
                    set_property -dict [list CONFIG.E4_HASH $::env(MC_HASH) CONFIG.E4_BUS_GAIN $::env(MC_U_Q24) CONFIG.E4_THRESHOLD $::env(MC_TRIP)] [get_bd_cells ax04b_realtime_0]
                    connect_bd_net [get_bd_pins ax04b_realtime_0/ch5_relay_o] [get_bd_pins adc_observer_0/ch5_relay_i]
                    connect_bd_net [get_bd_pins adc_observer_0/e4_frame_o] [get_bd_pins ax04b_realtime_0/e4_frame_i]
                }
                if {$e3} {set_property CONFIG.E3_PROFILE $e3 [get_bd_cells ax04b_realtime_0]}
                connect_bd_net [get_bd_pins ax04b_realtime_0/mechanical_zero_o] [get_bd_pins adc_observer_0/mechanical_zero_i]
                connect_bd_net [get_bd_pins ax04b_realtime_0/drive_status_i] [get_bd_pins adc_observer_0/drive_status_o]
            }
            connect_bd_net [get_bd_pins ax04b_realtime_0/ps_revoke_o] [get_bd_pins adc_observer_0/ax04b_ps_revoke_i]
            connect_bd_net [get_bd_pins ax04b_realtime_0/calibration_blocked_o] [get_bd_pins adc_observer_0/ax04b_calibration_blocked_i]
        }
    }
    puts "ADC_MREF_CLOCK_HZ=[get_property CONFIG.FREQ_HZ [get_bd_pins adc_observer_0/s_axi_aclk]]"
    create_bd_cell -type ip -vlnv xilinx.com:ip:smartconnect axi_adc
    set with_pwm [expr {[info exists ::env(MC_PWM)] && $::env(MC_PWM)==1}]
    if {$with_auto && (!$with_pwm || !$with_encoder)} {error "MC_AUTO requires the existing encoder and PWM paths"}
    set_property -dict [list CONFIG.NUM_SI 1 CONFIG.NUM_MI [expr {$profile ne "" ? 3 : ($with_pwm ? 2 : 1)}] CONFIG.NUM_CLKS 1] [get_bd_cells axi_adc]
    create_bd_cell -type ip -vlnv xilinx.com:ip:proc_sys_reset rst_pl0
    create_bd_cell -type ip -vlnv xilinx.com:ip:xlconstant zero
    set_property CONFIG.CONST_VAL 0 [get_bd_cells zero]
    if {[info exists ::env(MC_E4)] && $::env(MC_E4) == 1} {
        # No independent indication across R90 is routed on this assembly.
        # No PS override. Connect only a qualified, synchronized indication here.
        connect_bd_net [get_bd_pins zero/dout] [get_bd_pins ax04b_realtime_0/ch5_precharged_i]
    }
    create_bd_cell -type ip -vlnv xilinx.com:ip:xlconstant one
    set_property CONFIG.CONST_VAL 1 [get_bd_cells one]
    # Physical encoder pins remain unassigned. Explicit TEST_ABZ goes through
    # the existing receiver; its source remains stopped until a software command.
    if {$profile in {REAL AN706}} {
        foreach {pin port} {abz_a_i j16_qepa_i abz_b_i j16_qepb_i abz_z_i j16_qepz_i
            ax04b_erri_n_i j16_erri_n_i ax04b_erru_n_i j16_erru_n_i
            ax04b_ctrl_enable_o j16_ctrl_enable_o ax04b_pwm_enable_o j16_pwm_enable_o
            ax04b_relcon_o j16_relcon_o ax04b_encon_o j16_encon_o ax04b_f_reset_n_o j16_f_reset_n_o} {
            if {$e3 == 3 && $port in {j16_relcon_o j16_encon_o j16_f_reset_n_o}} {
                set selected [dict get {j16_relcon_o e3_relcon_o j16_encon_o e3_encon_o j16_f_reset_n_o e3_reset_n_o} $port]
                mc_external_pin ax04b_realtime_0/$selected $port
            } elseif {($e3 == 1 && $port eq "j16_relcon_o") || ($e3 == 2 && $port eq "j16_encon_o")} {
                mc_external_pin ax04b_realtime_0/e3_pulse_o $port
            } else {
                mc_external_pin adc_observer_0/$pin $port
            }
        }
    } else {
        connect_bd_net [get_bd_pins zero/dout] [get_bd_pins adc_observer_0/abz_a_i] \
            [get_bd_pins adc_observer_0/abz_b_i] [get_bd_pins adc_observer_0/abz_z_i]
        connect_bd_net [get_bd_pins one/dout] [get_bd_pins adc_observer_0/ax04b_erri_n_i] \
            [get_bd_pins adc_observer_0/ax04b_erru_n_i]
    }
    connect_bd_intf_net [get_bd_intf_pins $ps/M_AXI_HPM0_LPD] [get_bd_intf_pins axi_adc/S00_AXI]
    connect_bd_intf_net [get_bd_intf_pins axi_adc/M00_AXI] [get_bd_intf_pins adc_observer_0/s_axi]
    connect_bd_net [get_bd_pins $ps/pl_clk0] [get_bd_pins $ps/maxihpm0_lpd_aclk] \
        [get_bd_pins axi_adc/aclk] [get_bd_pins adc_observer_0/s_axi_aclk] [get_bd_pins rst_pl0/slowest_sync_clk]
    connect_bd_net [get_bd_pins $ps/pl_resetn0] [get_bd_pins rst_pl0/ext_reset_in]
    connect_bd_net [get_bd_pins zero/dout] [get_bd_pins rst_pl0/mb_debug_sys_rst]
    connect_bd_net [get_bd_pins one/dout] [get_bd_pins rst_pl0/dcm_locked] [get_bd_pins rst_pl0/aux_reset_in]
    connect_bd_net [get_bd_pins rst_pl0/interconnect_aresetn] [get_bd_pins axi_adc/aresetn]
    connect_bd_net [get_bd_pins rst_pl0/peripheral_aresetn] [get_bd_pins adc_observer_0/s_axi_aresetn]
    if {$profile ne ""} {
        mc_ax04b_realtime $ps
        set buffer_source [expr {$e3 == 3 ? "adc_observer_0/ax04b_ctrl_enable_o" : "one/dout"}]
        connect_bd_net [get_bd_pins $buffer_source] [get_bd_pins ax04b_realtime_0/e3_buffer_active_i]
    }
    if {$profile eq "AN706"} {
        foreach name {adc_db_i adc_busy_i adc_first_i adc_os_o adc_convst_o adc_reset_o adc_cs_n_o adc_rd_n_o} {
            mc_external_pin adc_observer_0/$name $name
        }
    } else {
        foreach name {adc_data_a_i adc_data_b_i adc_otr_a_i adc_otr_b_i adc_clk_a_o adc_clk_b_o} {
            make_bd_pins_external [get_bd_pins adc_observer_0/$name]
            set_property name $name [get_bd_ports ${name}_0]
        }
    }
    if {!$with_pwm} {
        create_bd_cell -type ip -vlnv xilinx.com:ip:xlconstant zero_seq
        set_property -dict [list CONFIG.CONST_VAL 0 CONFIG.CONST_WIDTH 32] [get_bd_cells zero_seq]
        connect_bd_net [get_bd_pins zero_seq/dout] [get_bd_pins adc_observer_0/auto_applied_seq_i]
        connect_bd_net [get_bd_pins zero/dout] [get_bd_pins adc_observer_0/auto_ready_i] [get_bd_pins adc_observer_0/auto_online_i]
        create_bd_cell -type ip -vlnv xilinx.com:ip:ila adc_ila
        set_property -dict [list CONFIG.C_MONITOR_TYPE Native CONFIG.C_NUM_OF_PROBES 1 CONFIG.C_PROBE0_WIDTH 64 \
            CONFIG.C_DATA_DEPTH 1024 CONFIG.C_EN_STRG_QUAL 1] [get_bd_cells adc_ila]
        connect_bd_net [get_bd_pins $ps/pl_clk0] [get_bd_pins adc_ila/clk]
        connect_bd_net [get_bd_pins adc_observer_0/debug_o] [get_bd_pins adc_ila/probe0]
    }
    if {$with_pwm} {
        source $root/hardware/axu5ev/motor_control/bd/pwm_clock.tcl
        mc_pwm_integrate $out $ps $profile
    }
    if {$profile ne ""} {
        set cpu_space [get_bd_addr_spaces $ps/Data]
        foreach {slave address} {adc_observer_0 0x80000000 pwm_control_0 0x80001000
            ax04b_realtime_0 0x80002000} {
            set regs [get_bd_addr_segs -of_objects [get_bd_intf_pins $slave/s_axi]]
            if {[llength $regs] != 1} {error "Expected one AXI-Lite register segment for $slave"}
            assign_bd_address -target_address_space $cpu_space -offset $address -range 4K $regs
        }
    } else {
        assign_bd_address
    }
    if {$with_pwm && $profile eq ""} {
        set_property offset 0x80000000 [get_bd_addr_segs $ps/Data/SEG_adc_observer_0_reg0]
        set_property range 4K [get_bd_addr_segs $ps/Data/SEG_adc_observer_0_reg0]
        set_property offset 0x80001000 [get_bd_addr_segs $ps/Data/SEG_pwm_control_0_reg0]
        set_property range 4K [get_bd_addr_segs $ps/Data/SEG_pwm_control_0_reg0]
    }
    validate_bd_design
    if {$profile ne ""} {mc_ax04b_check_ila}
    save_bd_design
    if {[get_property CONFIG.C_AUX_RESET_HIGH [get_bd_cells rst_pl0]] != 0} {error "aux reset polarity"}
    set f [open $out/integration_settings.txt w]
    puts $f "part=[get_property PART [current_project]]\nVivado=[version -short]"
    puts $f "pl_clock_pin_hz=[get_property CONFIG.FREQ_HZ [get_bd_pins $ps/pl_clk0]]"
    puts $f "actual_freq_mhz=[get_property CONFIG.PSU__CRL_APB__PL0_REF_CTRL__ACT_FREQMHZ $ps]"
    if {$profile eq ""} {
        puts $f "aux_reset_in=1;mb_debug_sys_rst=0;ABZ_TEST=$with_encoder;AUTO_FOC=$with_auto;physical_ABZ=not_connected;current_calibration=explicit_command"
    } else {
        puts $f "aux_reset_in=1;mb_debug_sys_rst=0;ABZ_TEST=$selftest;AUTO_FOC=$with_auto;physical_ABZ=[expr {$selftest ? "not_connected" : "J16_V0.3"}];current_calibration=explicit_command"
        puts $f "AX04B_PROFILE=$profile TEST_SOURCE=$selftest IRQ=PL_PS_IRQ0[format {[%d]} 0] IRQ_TYPE=level_high J16_motion_release=0"
    }
    foreach seg [get_bd_addr_segs -of_objects [get_bd_addr_spaces $ps/Data]] {
        puts $f "segment=$seg offset=[get_property OFFSET $seg] range=[get_property RANGE $seg]"
    }
    close $f
    generate_target all [get_files */design_1.bd]
    set wrapper [make_wrapper -files [get_files */design_1.bd] -top]
    add_files -norecurse $wrapper
    set adc_constraints [expr {$profile eq "AN706" ? "constraints_an706" : "constraints"}]
    add_files -fileset constrs_1 [mc_sources $root $adc_constraints]
    if {$profile in {REAL AN706}} {
        add_files -fileset constrs_1 [mc_sources $root constraints_real]
        set kind [expr {$profile eq "AN706" ? "constraints_an706_impl" : "constraints_real_impl"}]
        set impl_constraints [mc_sources $root $kind]
        if {[mc_qep_debug]} {
            lappend impl_constraints $root/hardware/axu5ev/motor_control/constraints/qep_observe_cdc.xdc
        }
        foreach constraint $impl_constraints {
            add_files -fileset constrs_1 $constraint
            set_property USED_IN_SYNTHESIS false [get_files $constraint]
        }
    }
    set_property top design_1_wrapper [current_fileset]
    update_compile_order -fileset sources_1
    if {$profile ne "AN706"} {write_hw_platform -fixed -file $out/ax03b3_adc_prebit.xsa}
    close_project
}

proc mc_ax04b_realtime {ps} {
    set cpu ax04b_realtime_0
    set obs adc_observer_0
    connect_bd_intf_net [get_bd_intf_pins axi_adc/M02_AXI] [get_bd_intf_pins $cpu/s_axi]
    connect_bd_net [get_bd_pins $ps/pl_clk0] [get_bd_pins $cpu/s_axi_aclk]
    connect_bd_net [get_bd_pins rst_pl0/peripheral_aresetn] [get_bd_pins $cpu/s_axi_aresetn]
    foreach {from to} {ax04b_frame_o frame_publish_i ax04b_frame_data_o frame_data_i
        ax04b_p0_o p0_i ax04b_p0_id_o p0_sample_id_i ax04b_fault_o fast_fault_i
        ax04b_invalidate_o invalidate_i} {
        connect_bd_net [get_bd_pins $obs/$from] [get_bd_pins $cpu/$to]
    }
    foreach {from to} {active_reference_o ax04b_reference_i active_valid_o ax04b_ref_valid_i
        inhibit_o ax04b_inhibit_i ctrl_enable_o ax04b_ctrl_enable_i} {
        connect_bd_net [get_bd_pins $cpu/$from] [get_bd_pins $obs/$to]
    }
    set interrupt_pin [get_bd_pins $ps/pl_ps_irq0]
    set interrupt_width [expr {[get_property LEFT $interrupt_pin]-[get_property RIGHT $interrupt_pin]+1}]
    if {$interrupt_width == 1} {
        connect_bd_net [get_bd_pins $cpu/irq_o] $interrupt_pin
    } else {
        create_bd_cell -type ip -vlnv xilinx.com:ip:xlconcat ax04b_irq_concat
        set_property -dict [list CONFIG.NUM_PORTS 2 CONFIG.IN0_WIDTH 1 \
            CONFIG.IN1_WIDTH [expr {$interrupt_width-1}]] [get_bd_cells ax04b_irq_concat]
        create_bd_cell -type ip -vlnv xilinx.com:ip:xlconstant ax04b_unused_irq
        set_property -dict [list CONFIG.CONST_VAL 0 CONFIG.CONST_WIDTH [expr {$interrupt_width-1}]] \
            [get_bd_cells ax04b_unused_irq]
        connect_bd_net [get_bd_pins $cpu/irq_o] [get_bd_pins ax04b_irq_concat/In0]
        connect_bd_net [get_bd_pins ax04b_unused_irq/dout] [get_bd_pins ax04b_irq_concat/In1]
        connect_bd_net [get_bd_pins ax04b_irq_concat/dout] $interrupt_pin
    }
    create_bd_cell -type ip -vlnv xilinx.com:ip:ila realtime_ila
}

proc mc_ax04b_ila_config {} {
    set ila [get_bd_cells realtime_ila]
    set_property -dict [list CONFIG.C_MONITOR_TYPE Native CONFIG.C_NUM_OF_PROBES 4 \
        CONFIG.C_DATA_DEPTH 8192] $ila
    set state_width [expr {[mc_qep_debug] ? 24 : 6}]
    set_property -dict [list CONFIG.C_PROBE0_WIDTH $state_width CONFIG.C_PROBE1_WIDTH 32 \
        CONFIG.C_PROBE2_WIDTH 32 CONFIG.C_PROBE3_WIDTH 128] $ila
    if {[mc_qep_debug]} {set_property CONFIG.C_EN_STRG_QUAL 1 $ila}
}

proc mc_ax04b_check_ila {} {
    set ila [get_bd_cells realtime_ila]
    if {[llength [get_bd_cells -filter {VLNV =~ "xilinx.com:ip:ila:*"}]] != 1 ||
        [get_property CONFIG.C_NUM_OF_PROBES $ila] != 4} {
        error "AX04B needs exactly one four-probe ILA"
    }
    set state_msb [expr {[mc_qep_debug] ? 23 : 5}]
    foreach {probe top_bit} [list 0 $state_msb 1 31 2 31 3 127] {
        set pin [get_bd_pins realtime_ila/probe$probe]
        if {[get_property LEFT $pin] != $top_bit || [get_property RIGHT $pin] != 0} {
            error "AX04B ILA narrowed probe $probe"
        }
    }
    set source [expr {[mc_qep_debug] ? "adc_observer_0/s_axi_aclk" : "pwm_clock/clk_out1"}]
    set expected [get_bd_nets -of_objects [get_bd_pins $source]]
    if {[get_bd_nets -of_objects [get_bd_pins realtime_ila/clk]] ne $expected} {
        error "AX04B ILA clock does not match $source"
    }
}

proc mc_ax04b_configure_combined_ila {} {
    # BASIC limits debug cores and probes. Pack status into one probe and
    # sample both related domains at 100 MHz to see the exact PWM valley.
    set old [get_bd_cells -quiet pwm_ila]
    if {[llength $old]} {delete_bd_objs $old}
    foreach pin [get_bd_pins -quiet realtime_ila/probe*] {
        set net [get_bd_nets -quiet -of_objects $pin]
        if {[llength $net]} {disconnect_bd_net $net $pin}
    }
    mc_ax04b_ila_config
    set clock [get_bd_pins realtime_ila/clk]
    if {[mc_qep_debug]} {
        connect_bd_net [get_bd_pins adc_observer_0/s_axi_aclk] $clock
        foreach {probe signal} {
            0 qep_debug_state_o 1 qep_debug_count_o 2 qep_debug_illegal_o 3 qep_debug_frame_o
        } {
            connect_bd_net [get_bd_pins adc_observer_0/$signal] [get_bd_pins realtime_ila/probe$probe]
        }
        return
    }
    set net [get_bd_nets -quiet -of_objects $clock]
    set source [get_bd_pins pwm_clock/clk_out1]
    if {$net ne [get_bd_nets -of_objects $source]} {
        if {[llength $net]} {disconnect_bd_net $net $clock}
        connect_bd_net $source $clock
    }
    set obs adc_observer_0
    set cpu ax04b_realtime_0
    set flags ax04b_probe_flags
    if {![llength [get_bd_cells -quiet $flags]]} {
        create_bd_cell -type ip -vlnv xilinx.com:ip:xlconcat $flags
        set_property CONFIG.NUM_PORTS 6 [get_bd_cells $flags]
        set bit 0
        foreach signal [list $obs/ax04b_p0_o $obs/ax04b_frame_o $cpu/irq_o \
            $cpu/active_valid_o $cpu/inhibit_o $obs/ax04b_fault_o] {
            connect_bd_net [get_bd_pins $signal] [get_bd_pins $flags/In$bit]
            incr bit
        }
    }
    set probe 0
    foreach signal [list $flags/dout $obs/ax04b_p0_id_o $cpu/active_target_o pwm_control_0/debug_o] {
        connect_bd_net [get_bd_pins $signal] [get_bd_pins realtime_ila/probe$probe]
        incr probe
    }
}
