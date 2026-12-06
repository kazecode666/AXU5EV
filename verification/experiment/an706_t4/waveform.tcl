open_vcd chain.vcd
set tb /an706_chain_tb
foreach signal {p0 p0_id adc_clock adc_busy adc_cs adc_rd frame_publish irq ref_valid armed ctrl_enable
    adc/raw_strobe adc/result_strobe adc/result_id adc/join_event adc/controller/capture_valid
    adc/controller/capture_id adc/controller/foc_vdc adc/controller/foc_result_pulse auto_valid
    bridge/applied bridge/active_seq adc/phase realtime_axi/accept_commit pwm_stop} {
    log_vcd [get_objects ${tb}/${signal}]
}
run 1 ms
close_vcd
run all
quit
