# Read-only post-route inspection. No added constraints or design changes.
set hw [file normalize [lindex $argv 0]]
set reports $hw/reports
open_project -read_only $hw/project/ax02a_ps.xpr
open_run impl_1
set commands [get_cells -hier -filter {NAME =~ */addr_control_q_reg* || NAME =~ */addr_io_q_reg* ||
    NAME =~ */data_stop_q_reg* || NAME =~ */data_zero_q_reg*}]
set release [get_cells -hier -filter {NAME =~ */auto_release_reg*}]
set clear [get_pins -of_objects $release -filter {REF_PIN_NAME == CLR}]
if {![llength $commands] || ![llength $clear]} {error "Missing revoke endpoints"}
# Report both polarities per startpoint, including STOP even when IO dominates.
set fd [open $reports/revoke_detail.rpt w]
set reset_count [get_cells -hier -filter {NAME =~ */reset_left_reg*}]
foreach source [concat $commands $reset_count] {
    foreach delay {max min} {
        puts $fd "START $source $delay"
        puts $fd [report_timing -from $source -to $clear -delay_type $delay -max_paths 2 -input_pins -return_string]
    }
}
close $fd
if {$argc > 1 && [lindex $argv 1] eq "detail"} {
    close_project
    puts MBDL4_DETAIL_COMPLETE
    exit
}
report_timing -from $commands -to $clear -delay_type min -max_paths 8 -nworst 4 -input_pins \
    -file $reports/ps_revoke_removal.rpt
set ports [get_ports {j16_pwm_h_o[*] j16_pwm_l_o[*] j16_pwm_enable_o j16_relcon_o j16_encon_o j16_f_reset_n_o}]
if {[llength $ports] != 10} {error "Missing J16 outputs"}
set fd [open $reports/output_paths.rpt w]
foreach port $ports {
    set sources [all_fanin -flat -startpoints_only -to $port]
    if {![llength $sources]} {error "No source for $port"}
    puts $fd "PORT $port starts [llength $sources]"
    foreach point $sources {puts $fd "  $point"}
    puts $fd [report_timing -to $port -delay_type min_max -max_paths 2 -input_pins -return_string]
}
close $fd
close_project
puts MBDL4_PATH_REPORTS_COMPLETE
