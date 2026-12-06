# 装配后的时钟来自 PS；参数与独立采集验证一致。
set an706_data [get_ports {adc_db_i[*] adc_first_i}]
set an706_capture_regs [get_cells -hier -filter {NAME =~ *capture_db_q_reg* || NAME =~ *capture_first_q_reg*}]
set an706_clk [get_clocks -of_objects [get_pins -of_objects $an706_capture_regs -filter {REF_PIN_NAME == C}]]
set an706_controls [get_ports {adc_rd_n_o adc_cs_n_o adc_convst_o adc_reset_o}]
set an706_busy_meta [get_cells -hier -filter {NAME =~ *busy_meta_q_reg}]
set_output_delay -clock $an706_clk -max 12.0 $an706_controls
set_output_delay -clock $an706_clk -min 0.0 $an706_controls
set_input_delay -clock $an706_clk -max 50.0 $an706_data
set_input_delay -clock $an706_clk -min 20.0 $an706_data
set_multicycle_path 3 -setup -from $an706_data -to $an706_capture_regs
set_multicycle_path 2 -hold -from $an706_data -to $an706_capture_regs
set_false_path -from [get_ports adc_busy_i] -to [get_pins -of_objects $an706_busy_meta -filter {REF_PIN_NAME == D}]
set qep_regs [get_cells -hier -filter {NAME =~ *encoder.receiver/sync1_reg* && ASYNC_REG == TRUE}]
set qep_first [get_pins -of_objects $qep_regs -filter {REF_PIN_NAME == D}]
set_false_path -from [get_ports {j16_qepa_i j16_qepb_i j16_qepz_i}] -to $qep_first
set j16_fault_regs [get_cells -hier -filter {
    (NAME =~ *erri_diag_sync_reg?0? || NAME =~ *erru_diag_sync_reg?0?) && ASYNC_REG == TRUE}]
set j16_fault_first [get_pins -of_objects $j16_fault_regs -filter {REF_PIN_NAME == D}]
set_false_path -from [get_ports {j16_erri_n_i j16_erru_n_i}] -to $j16_fault_first
