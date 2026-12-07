`timescale 1ns/1ps

module an706_capture_candidate_tb;
    localparam logic [127:0] CODES_A = 128'h0008_0087_8006_7ff5_0004_fff3_8002_7ff1;
    localparam logic [127:0] CODES_B = ~CODES_A;
    logic clk = 0;
    logic reset = 1;
    logic [127:0] stimulus = CODES_A;
    wire convst, adc_reset, cs_n, rd_n, busy, first_data;
    wire [15:0] db;
    wire [31:0] acquisition;
    wire [95:0] identity;
    wire [127:0] words, counters;
    wire [2:0] os, pwm_h, pwm_l;
    wire pwm_enable, relcon, encon, reset_n, ctrl_enable;
    int valid_frames = 0;
    int words_latched = 0;
    logic [31:0] previous_id;
    logic [63:0] previous_tick;

    always #10 clk = ~clk;

    an706_capture_test dut (
        .clk_i(clk), .reset_i(reset), .adc_busy_i(busy), .adc_first_i(first_data), .adc_db_i(db),
        .adc_convst_o(convst), .adc_reset_o(adc_reset), .adc_cs_n_o(cs_n), .adc_rd_n_o(rd_n),
        .adc_os_o(os), .acquisition_o(acquisition), .frame_identity_o(identity),
        .frame_words_o(words), .counters_o(counters), .j16_pwm_h_o(pwm_h), .j16_pwm_l_o(pwm_l),
        .j16_pwm_enable_o(pwm_enable), .j16_relcon_o(relcon), .j16_encon_o(encon),
        .j16_f_reset_n_o(reset_n), .j16_ctrl_enable_o(ctrl_enable)
    );
    ad7606_model adc (
        .convst_i(convst), .reset_i(adc_reset), .cs_n_i(cs_n), .rd_n_i(rd_n), .words_i(stimulus),
        .busy_rise_ns_i(45), .conversion_ns_i(4200), .access_ns_i(37),
        .no_busy_i(1'b0), .no_busy_fall_i(1'b0), .force_busy_i(1'b0),
        .bad_first_i(1'b0), .interrupt_read_i(1'b0), .busy_o(busy), .first_o(first_data), .db_o(db)
    );

    initial begin
        repeat (4) @(negedge clk);
        reset = 0;
        #32_000_000;
        $fatal(1, "Capture candidate did not publish eight valid frames");
    end

    always @(negedge clk) begin
        if ({pwm_h, pwm_l, pwm_enable, relcon, encon, ctrl_enable, reset_n, os} !== 14'h0008)
            $fatal(1, "Capture candidate external outputs differ from fixed values");
        if (acquisition[16]) begin
            if (words_latched >= 8 || acquisition[19:17] !== 3'(words_latched) ||
                acquisition[20] !== (words_latched == 0) ||
                acquisition[15:0] !== stimulus[words_latched * 16 +: 16])
                $fatal(1, "Latched ILA sample differs from ADC model");
            words_latched++;
        end
        if (acquisition[26]) begin
            if (!acquisition[27]) begin
                if (valid_frames || acquisition[30:28] !== 3'd1)
                    $fatal(1, "Unexpected invalid frame");
            end else begin
                if (words_latched != 8 || words !== stimulus || acquisition[30:28] !== 3'd0)
                    $fatal(1, "Published ILA frame differs from ADC result");
                if (valid_frames && (identity[95:32] - previous_tick != 5000 ||
                                     identity[31:0] - previous_id != 1))
                    $fatal(1, "Independent acquisition slot or identity is discontinuous");
                previous_tick = identity[95:32];
                previous_id = identity[31:0];
                stimulus = stimulus == CODES_A ? CODES_B : CODES_A;
                words_latched = 0;
                valid_frames++;
                if (valid_frames == 8) begin
                    if (counters[31:0] !== 32'd8 || counters[95:32] !== 64'd0 || counters[127:96] == 0)
                        $fatal(1, "Capture ILA counters differ from startup and eight conversions");
                    $display("AN706_CAPTURE_WRAPPER_PASS frames=8 words=64 slot_ticks=5000 skipped=%0d", counters[127:96]);
                    $finish;
                end
            end
        end
    end
endmodule
