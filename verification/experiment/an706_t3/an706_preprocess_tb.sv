`timescale 1ns/1ps

module an706_preprocess_tb;
    import AX03C_AN706_AN706_Preprocess_pkg::*;
    logic clk = 0, reset = 1;
    logic sample_strobe, raw_valid, config_apply, cal_start, cal_abort, cal_clear, zero_current;
    logic [31:0] sample_id, config_version;
    logic [63:0] sample_tick;
    logic [4:0] channel_enable;
    vector_of_signed_logic_16 raw_code [0:4];
    vector_of_signed_logic_32 bias_seed_q16 [0:4], gain_seed_q24 [0:4];
    wire ce_out, idc_valid, vdc_valid, foc_valid, result_strobe;
    wire cal_busy, cal_done, config_rejected, cal_failed;
    wire [2:0] phase_valid;
    wire [31:0] result_id, vdc_q24, foc_vdc_q24;
    wire [63:0] result_tick;
    wire [15:0] cal_count;
    wire signed [31:0] idc_q24;
    wire signed [63:0] i_sum_q24;
    wire vector_of_signed_logic_32 current_q24 [0:2], active_bias_q16 [0:4];
    wire vector_of_unsigned_logic_32 result_version [0:4], active_version [0:4];
    int stim_file, result_file, rows, words;
    int current_row, frame_rows, checks;

    AX03C_AN706_AN706_Preprocess dut (
        .clk(clk), .reset(reset), .clk_enable(1'b1),
        .sample_strobe(sample_strobe), .raw_valid(raw_valid), .raw_code(raw_code),
        .sample_id(sample_id), .sample_tick(sample_tick), .config_apply(config_apply),
        .config_version(config_version), .bias_seed_q16(bias_seed_q16),
        .gain_seed_q24(gain_seed_q24), .channel_enable(channel_enable), .cal_start(cal_start),
        .cal_abort(cal_abort), .cal_clear(cal_clear), .zero_current(zero_current),
        .ce_out(ce_out), .current_q24(current_q24), .idc_q24(idc_q24), .vdc_q24(vdc_q24),
        .i_sum_q24(i_sum_q24), .phase_valid(phase_valid), .idc_valid(idc_valid),
        .vdc_valid(vdc_valid), .foc_valid(foc_valid), .foc_vdc_q24(foc_vdc_q24),
        .result_id(result_id), .result_tick(result_tick), .result_strobe(result_strobe),
        .result_version(result_version), .active_bias_q16(active_bias_q16),
        .active_version(active_version), .cal_count(cal_count), .cal_busy(cal_busy),
        .cal_done(cal_done), .config_rejected(config_rejected), .cal_failed(cal_failed)
    );
    always #10 clk = ~clk;

    task automatic drive;
        words = $fscanf(stim_file, "%h %h", sample_strobe, raw_valid);
        for (int k = 0; k < 5; k++) words += $fscanf(stim_file, "%h", raw_code[k]);
        words += $fscanf(stim_file, "%h %h %h %h", sample_id, sample_tick, config_apply, config_version);
        for (int k = 0; k < 5; k++) words += $fscanf(stim_file, "%h", bias_seed_q16[k]);
        for (int k = 0; k < 5; k++) words += $fscanf(stim_file, "%h", gain_seed_q24[k]);
        for (int k = 0; k < 5; k++) words += $fscanf(stim_file, "%h", channel_enable[k]);
        words += $fscanf(stim_file, "%h %h %h %h", cal_start, cal_abort, cal_clear, zero_current);
        if (words != 30) $fatal(1, "Input fixture length at row %0d", current_row);
    endtask

    task automatic compare_hex(input string name, input logic [63:0] observed);
        logic [63:0] expected;
        if ($fscanf(result_file,"%h",expected) != 1)
            $fatal(1, "Expected fixture missing at row %0d, port %s", current_row, name);
        if (observed !== expected)
            $fatal(1, "row %0d %s expected %h actual %h", current_row, name, expected, observed);
        checks++;
    endtask

    initial begin
        stim_file = $fopen("stimulus.hex","r");
        result_file = $fopen("model_outputs.hex","r");
        if (!stim_file || !result_file || !$value$plusargs("rows=%d",rows) || rows < 1 || rows > 100000)
            $fatal(1, "Missing numeric evidence or row count");
        repeat (2) @(negedge clk);
        reset = 0;
        for (current_row = 1; current_row <= rows; current_row++) begin
            drive();
            #1;
            if (ce_out !== 1'b1) $fatal(1, "Missing clock enable");
            for (int k=0; k<3; k++) compare_hex("current_q24",64'($unsigned(current_q24[k])));
            compare_hex("idc_q24",64'($unsigned(idc_q24)));
            compare_hex("vdc_q24",64'(vdc_q24));
            compare_hex("i_sum_q24",$unsigned(i_sum_q24));
            for (int k=0; k<3; k++) compare_hex("phase_valid",64'(phase_valid[k]));
            compare_hex("idc_valid",64'(idc_valid));
            compare_hex("vdc_valid",64'(vdc_valid));
            compare_hex("foc_valid",64'(foc_valid));
            compare_hex("foc_vdc_q24",64'(foc_vdc_q24));
            compare_hex("result_id",64'(result_id));
            compare_hex("result_tick",result_tick);
            compare_hex("result_strobe",64'(result_strobe));
            for (int k=0; k<5; k++) compare_hex("result_version",64'(result_version[k]));
            for (int k=0; k<5; k++) compare_hex("active_bias_q16",64'($unsigned(active_bias_q16[k])));
            for (int k=0; k<5; k++) compare_hex("active_version",64'(active_version[k]));
            compare_hex("cal_count",64'(cal_count));
            compare_hex("cal_busy",64'(cal_busy));
            compare_hex("cal_done",64'(cal_done));
            compare_hex("config_rejected",64'(config_rejected));
            compare_hex("cal_failed",64'(cal_failed));
            if (result_strobe) frame_rows++;
            @(negedge clk);
        end
        reset = 1;
        @(negedge clk);
        if (result_strobe !== 1'b0 || foc_valid !== 1'b0 || vdc_q24 !== 32'd0 ||
            cal_count !== 16'd0 || active_version[0] !== 32'd0 || current_q24[0] !== 32'd0)
            $fatal(1, "Synchronous reset left a calibrated frame or state");
        $fclose(stim_file);
        $fclose(result_file);
        $display("AX03C_AN706_RTL_PASS rows=%0d frames=%0d comparisons=%0d",rows,frame_rows,checks);
        $finish;
    end
endmodule
