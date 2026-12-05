# Debug-only input tap. Do not waive timing between the synchronizer stages.
set observe_ff [get_cells -quiet -hier -filter {NAME =~ */qep_observe_meta_reg* && ASYNC_REG == TRUE}]
set observe_d [get_pins -of_objects $observe_ff -filter {REF_PIN_NAME == D}]
set_false_path -from [get_ports {j16_qepa_i j16_qepb_i j16_qepz_i}] -to $observe_d
