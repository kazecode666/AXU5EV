# For the standalone core with clk_i constrained to 20 ns. When integrated,
# bind these constraints to the instance and its actual P0 clock and I/O ports.
set an706_clk [get_clocks -of_objects [get_ports clk_i]]
set an706_db [get_ports {adc_db_i[*] adc_first_i}]
set an706_controls [get_ports {adc_rd_n_o adc_cs_n_o adc_convst_o adc_reset_o}]
set an706_capture_regs [get_cells -hier -filter {NAME =~ *capture_db_q_reg* || NAME =~ *capture_first_q_reg*}]
set an706_busy_meta [get_cells -hier -filter {NAME =~ *busy_meta_q_reg}]
if {[llength $an706_clk] != 1 || [llength $an706_db] != 17 ||
    [llength $an706_controls] != 4 || [llength $an706_capture_regs] != 17 ||
    [llength $an706_busy_meta] != 1} {
    error "AN706 timing port/register binding mismatch"
}

# RD assertion is generated from clk_i. Budget 8 ns FPGA clock-to-pad,
# 5 ns external flight/uncertainty and 37 ns ADC access. Capture is at +60 ns.
# For hold, the earliest external change on a successful read is RD
# deassertion 20 ns after capture, before even counting pad/PCB delay.
# The setup and hold delays therefore describe distinct bus transitions.
set_output_delay -clock $an706_clk -max 12.0 $an706_controls
set_output_delay -clock $an706_clk -min 0.0 $an706_controls
set_input_delay -clock $an706_clk -max 50.0 $an706_db
set_input_delay -clock $an706_clk -min 20.0 $an706_db
set_multicycle_path 3 -setup -from $an706_db -to $an706_capture_regs
set_multicycle_path 2 -hold  -from $an706_db -to $an706_capture_regs

# BUSY alone is asynchronous. The synchronizer interstage path remains timed.
set_false_path -from [get_ports adc_busy_i] -to $an706_busy_meta
