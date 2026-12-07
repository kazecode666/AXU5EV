`timescale 1ns/1ps

// The acquisition-only candidate has no PS control path, PWM, FOC or J16 inputs.
module an706_capture_test (
    input wire clk_i,
    input wire reset_i,
    input wire adc_busy_i,
    input wire adc_first_i,
    input wire [15:0] adc_db_i,
    output wire adc_convst_o,
    output wire adc_reset_o,
    output wire adc_cs_n_o,
    output wire adc_rd_n_o,
    output wire [2:0] adc_os_o,
    output wire [31:0] acquisition_o,
    output wire [95:0] frame_identity_o,
    output wire [127:0] frame_words_o,
    output wire [127:0] counters_o,
    output wire [2:0] j16_pwm_h_o,
    output wire [2:0] j16_pwm_l_o,
    output wire j16_pwm_enable_o,
    output wire j16_relcon_o,
    output wire j16_encon_o,
    output wire j16_f_reset_n_o,
    output wire j16_ctrl_enable_o
);
    reg [12:0] phase;
    reg [63:0] tick;
    reg [31:0] sample_id;
    wire sample = phase == 13'd0;
    wire frame_strobe, frame_valid;
    wire [2:0] frame_error;
    wire [21:0] read_debug;

    always @(posedge clk_i) begin
        if (reset_i) begin
            phase <= 13'd0;
            tick <= 64'd0;
            sample_id <= 32'd0;
        end else begin
            phase <= phase == 13'd4999 ? 13'd0 : phase + 1'b1;
            tick <= tick + 1'b1;
            if (sample)
                sample_id <= sample_id + 1'b1;
        end
    end

    an706_capture capture (
        .clk_i(clk_i), .reset_i(reset_i), .sample_i(sample),
        .sample_id_i(sample_id), .sample_tick_i(tick),
        .adc_busy_i(adc_busy_i), .adc_first_i(adc_first_i), .adc_db_i(adc_db_i),
        .adc_convst_o(adc_convst_o), .adc_reset_o(adc_reset_o), .adc_cs_n_o(adc_cs_n_o),
        .adc_rd_n_o(adc_rd_n_o), .adc_os_o(adc_os_o),
        .frame_strobe_o(frame_strobe), .frame_valid_o(frame_valid), .frame_error_o(frame_error),
        .frame_id_o(frame_identity_o[31:0]), .frame_tick_o(frame_identity_o[95:32]), .frame_words_o(frame_words_o),
        .convst_count_o(counters_o[31:0]), .timeout_count_o(counters_o[63:32]),
        .read_error_count_o(counters_o[95:64]), .skipped_count_o(counters_o[127:96]),
        .read_debug_o(read_debug)
    );

    assign acquisition_o = {sample, frame_error, frame_valid, frame_strobe,
                            adc_reset_o, adc_rd_n_o, adc_cs_n_o, adc_convst_o, read_debug};
    assign {j16_pwm_h_o, j16_pwm_l_o, j16_pwm_enable_o, j16_relcon_o,
            j16_encon_o, j16_ctrl_enable_o} = 10'd0;
    assign j16_f_reset_n_o = 1'b1;
endmodule
