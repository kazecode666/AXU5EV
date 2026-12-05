run 30 ms
open_vcd capture.vcd
set tb /an706_capture_tb
foreach signal {reset sample sample_id sample_tick convst adc_reset busy cs_n rd_n first_data db done valid error_code frame_id frame_tick words convst_count timeout_count read_errors skipped dut/channel_q} {
    log_vcd [get_objects ${tb}/${signal}]
}
run all
close_vcd
quit
