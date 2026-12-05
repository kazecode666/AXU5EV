`timescale 1ns/1ps

module an706_capture_tb;
    localparam logic [127:0] CODES_A = 128'h2468_1357_4321_2469_ffff_8000_7fff_0000;
    localparam logic [127:0] CODES_B = 128'ha0a8_a0a7_a0a6_a0a5_a0a4_a0a3_a0a2_a0a1;
    localparam int LAST_PUBLISH_PHASE = 271, CONTINUOUS_SLOTS = 16;
    logic clk = 0;
    logic reset = 1;
    logic sample = 0;
    logic [31:0] sample_id = 0;
    logic [63:0] sample_tick = 0;
    logic [127:0] stimulus = CODES_A;
    int unsigned rise_ns = 45, conversion_ns = 4200, access_ns = 37;
    logic no_busy = 0, no_fall = 0, force_busy = 0, bad_first = 0, interrupt_read = 0;

    wire convst, adc_reset, cs_n, rd_n, busy, first_data, done, valid;
    wire [15:0] db;
    wire [2:0] os, error_code;
    wire [31:0] frame_id, convst_count, timeout_count, read_errors, skipped;
    wire [63:0] frame_tick;
    wire [127:0] words;
    int checks = 0, reads = 0, decisions = 0;
    int slots = 0, slot_decisions = 0, reset_aborts = 0;
    logic slot_open = 0;
    logic [31:0] slot_id;
    logic [63:0] slot_tick;
    time slot_p0;
    time slot_negedge, cs_fall, rd_fall, rd_rise;
    time convst_rise = 0, convst_fall = 0, reset_rise = 0, reset_fall = 0;
    time pl_reset_rise = 0;
    time max_latency = 0;
    logic have_slot = 0;
    logic [127:0] previous_words = '0;
    integer csv;
    always #10 clk = ~clk;

    an706_capture dut (
        .clk_i(clk), .reset_i(reset), .sample_i(sample), .sample_id_i(sample_id),
        .sample_tick_i(sample_tick), .adc_busy_i(busy), .adc_first_i(first_data), .adc_db_i(db),
        .adc_convst_o(convst), .adc_reset_o(adc_reset), .adc_cs_n_o(cs_n), .adc_rd_n_o(rd_n),
        .adc_os_o(os), .frame_strobe_o(done), .frame_valid_o(valid), .frame_error_o(error_code),
        .frame_id_o(frame_id), .frame_tick_o(frame_tick), .frame_words_o(words),
        .convst_count_o(convst_count), .timeout_count_o(timeout_count),
        .read_error_count_o(read_errors), .skipped_count_o(skipped)
    );
    ad7606_model adc (
        .convst_i(convst), .reset_i(adc_reset), .cs_n_i(cs_n), .rd_n_i(rd_n), .words_i(stimulus),
        .busy_rise_ns_i(rise_ns), .conversion_ns_i(conversion_ns), .access_ns_i(access_ns),
        .no_busy_i(no_busy), .no_busy_fall_i(no_fall), .force_busy_i(force_busy),
        .bad_first_i(bad_first), .interrupt_read_i(interrupt_read),
        .busy_o(busy), .first_o(first_data), .db_o(db)
    );

    task automatic check(input logic condition, input string message);
        if (condition !== 1'b1)
            $fatal(1, "%s at %0t", message, $time);
        checks++;
    endtask

    always @(posedge reset) pl_reset_rise = $time;
    always @(posedge adc_reset) reset_rise = $time;
    always @(negedge adc_reset) begin
        if (reset_rise != 0) check($time - reset_rise == 80, "RESET width");
        reset_fall = $time;
    end
    always @(posedge convst) begin
        check(sample, "CONVST must coincide with P0");
        check(!busy && !adc_reset && cs_n && rd_n && os == 0, "legal CONVST controls");
        check(reset_fall != 0 && $time - reset_fall >= 1000, "post-RESET guard");
        if (convst_fall != 0) check($time - convst_fall >= 25, "CONVST low width");
        convst_rise = $time;
    end
    always @(negedge convst) begin
        if (convst_rise != 0 && !reset) check($time - convst_rise == 60, "CONVST high width");
        convst_fall = $time;
    end
    always @(negedge cs_n) begin
        check(!busy && rd_n, "CS must follow end of conversion");
        cs_fall = $time;
        reads = 0;
    end
    always @(negedge rd_n) begin
        check(!cs_n && !busy, "RD must be selected with completed conversion");
        if (reads == 0) check($time - cs_fall == 20, "CS setup");
        else check($time - rd_rise == 40, "RD high width");
        rd_fall = $time;
        reads++;
        #59;
        if (!reset && !interrupt_read && pl_reset_rise <= rd_fall) begin
            check(!rd_n && !cs_n, "bus stable before capture");
            check(db === adc.sampled[(reads - 1) * 16 +: 16], "word at capture edge");
        end
    end
    always @(posedge rd_n) begin
        if (!cs_n && !reset) check($time - rd_fall == 80, "RD low width");
        rd_rise = $time;
    end
    always @(negedge clk) begin
        if (!reset) begin
            check(done || words === previous_words, "atomic public word bank");
            if (done) begin
                decisions++;
                if (valid) begin
                    check(reads == 8 && cs_n && rd_n, "eight reads before publish");
                    check($time - 10 - rd_rise == 40, "last RD to publish");
                end
            end
        end
        previous_words = words;
    end

    // Score every clock of the slot, including the interval after the expected result.
    always @(posedge clk) begin
        if (reset) begin
            if (slot_open && slot_decisions == 0) reset_aborts++;
            slot_open = 0;
        end else begin
            if (sample) begin
                if (slot_open) check(slot_decisions == 1, "prior slot has exactly one decision");
                slot_open = 1;
                slot_decisions = 0;
                slot_id = sample_id;
                slot_tick = sample_tick;
                slot_p0 = $time;
                slots++;
            end
            #1;
            if (done) begin
                check(slot_open && slot_decisions == 0, "unexpected or duplicate decision");
                check(frame_id == slot_id && frame_tick == slot_tick, "slot identity");
                check(($time - 1 - slot_p0) <= LAST_PUBLISH_PHASE * 20, "slot deadline");
                slot_decisions++;
            end
        end
    end

    task automatic launch_slot(input logic [31:0] id);
        if (have_slot) begin
            while ($time < slot_negedge + 100000) @(negedge clk);
            check($time - slot_negedge == 100000, "100 us frame cadence");
        end else
            @(negedge clk);
        have_slot = 1;
        slot_negedge = $time;
        sample_id = id;
        sample_tick = 64'h100000000 + 64'(($time + 10) / 20);
        sample = 1;
        @(negedge clk);
        sample = 0;
    endtask

    task automatic expect_result(input string name, input logic [2:0] expected_error,
                                 input logic [127:0] expected_words,
                                 input logic expect_convst, input int expected_latency = -1);
        time latency;
        for (int i = 0; i < LAST_PUBLISH_PHASE && !done; i++)
            @(negedge clk);
        check(done, "decision by P271");
        check(frame_id == sample_id && frame_tick == sample_tick, "P0 identity retained");
        check(valid == (expected_error == 0) && error_code == expected_error, "decision status");
        check(words === expected_words, "coherent bank or zero on failure");
        check((convst_rise == slot_negedge + 10) == expect_convst, "CONVST accounting");
        latency = $time - slot_negedge - 20;
        if (expected_latency >= 0) check(latency == expected_latency, "exact BUSY boundary phase");
        if (valid && latency > max_latency) max_latency = latency;
        $fdisplay(csv, "%s,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%032h",
                  name, sample_id, sample_tick, slot_negedge + 10, $time - 10,
                  latency, valid, error_code, expect_convst, words);
        @(negedge clk);
        check(!done, "single-cycle strobe");
    endtask

    task automatic continuous_cases;
        // Drive the fixed slots independently of the ADC response and the scoreboard.
        fork
            begin
                for (int n = 0; n < CONTINUOUS_SLOTS; n++)
                    launch_slot(32'(4000 + 500*n));
            end
            begin
                for (int n = 0; n < CONTINUOUS_SLOTS; n++) begin
                    @(posedge sample);
                    stimulus = n[0] ? CODES_A : CODES_B;
                    rise_ns = 41 + (n % 5);
                    conversion_ns = 4200;
                    access_ns = 37;
                    case (n)
                        0: conversion_ns = 4399 - rise_ns; // 1 ns before P220
                        1: conversion_ns = 4401 - rise_ns; // 1 ns after P220
                        2: begin rise_ns = 159; conversion_ns = 3900; end
                        3: begin rise_ns = 161; conversion_ns = 3900; end
                        default: ;
                    endcase
                    @(negedge clk);
                    case (n)
                        0: expect_result("last_busy_fall", 0, CODES_B, 1, 5420);
                        1: expect_result("late_busy_fall", 3, '0, 1, 4440);
                        2: expect_result("last_busy_rise", 0, CODES_B, 1, 5080);
                        3: expect_result("late_busy_rise", 2, '0, 1, 200);
                        default: expect_result("continuous", 0, stimulus, 1);
                    endcase
                end
            end
        join
    endtask

    initial begin
        csv = $fopen("capture_frames.csv", "w");
        if (csv == 0) $fatal(1, "cannot open capture_frames.csv");
        $fdisplay(csv, "scenario,frame_id,frame_tick,p0_ns,publish_ns,latency_ns,valid,error,convst,words_ch8_to_ch1");
        repeat (2) @(negedge clk);
        reset = 0;
        launch_slot(32'd500);
        expect_result("startup_skip", 1, '0, 0);
        @(posedge adc_reset);
        check($time == 30_000_030, "default 30 ms startup before ADC reset");
        have_slot = 0;
        #2000;

        launch_slot(32'hfffffe0c);
        stimulus = CODES_B; // after the first CONVST, before the ADC is read
        expect_result("slow_codes_a", 0, CODES_A, 1);
        rise_ns = 41;
        conversion_ns = 4198;
        access_ns = 30;
        launch_slot(32'd0);
        expect_result("wrap_codes_b", 0, CODES_B, 1);
        no_busy = 1;
        launch_slot(32'd500);
        expect_result("busy_stuck_low", 2, '0, 1);
        no_busy = 0;
        no_fall = 1;
        launch_slot(32'd1000);
        expect_result("busy_stuck_high", 3, '0, 1);
        no_fall = 0;
        force_busy = 1;
        launch_slot(32'd1500);
        expect_result("busy_already_high", 1, '0, 0);
        force_busy = 0;
        bad_first = 1;
        launch_slot(32'd2000);
        expect_result("firstdata_wrong", 4, '0, 1);
        bad_first = 0;
        stimulus = CODES_A;
        launch_slot(32'd2500);
        expect_result("recover_firstdata", 0, CODES_A, 1);
        interrupt_read = 1;
        launch_slot(32'd3000);
        expect_result("partial_read_abort", 5, '0, 1);
        check(reads == 4, "partial frame discarded after four reads");
        interrupt_read = 0;
        launch_slot(32'd3500);
        expect_result("recover_partial", 0, CODES_A, 1);
        check(convst_count == 8 && timeout_count == 2 && read_errors == 2 && skipped == 2,
              "diagnostic counters");
        check(max_latency <= 5400, "data sheet stimulus budget");
        continuous_cases();
        check(max_latency == LAST_PUBLISH_PHASE * 20, "protocol boundary covered");
        check(convst_count == 8 + CONTINUOUS_SLOTS && timeout_count == 4 &&
              read_errors == 2 && skipped == 2, "continuous diagnostic counters");

        launch_slot(32'(4000 + 500*CONTINUOUS_SLOTS));
        @(negedge rd_n);
        @(negedge clk);
        reset = 1;
        @(negedge clk);
        check(!done && !valid && cs_n && rd_n && words === 128'b0, "reset abort clears frame");
        reset = 0;
        launch_slot(32'(4500 + 500*CONTINUOUS_SLOTS));
        expect_result("reset_restarts_guard", 1, '0, 0);
        @(posedge adc_reset);
        have_slot = 0;
        #2000;
        stimulus = CODES_B;
        launch_slot(32'(5000 + 500*CONTINUOUS_SLOTS));
        expect_result("recover_reset", 0, CODES_B, 1);
        check(convst_count == 1 && skipped == 1 && timeout_count == 0 && read_errors == 0,
              "reset clears counters");
        while ($time < slot_negedge + 100000) @(negedge clk);
        check(slot_decisions == 1 && decisions == 12 + CONTINUOUS_SLOTS &&
              reset_aborts == 1 && slots == decisions + reset_aborts,
              "all slots accounted for including final slot and reset abort");
        $fclose(csv);
        $display("AN706_CAPTURE_PASS checks=%0d decisions=%0d max_latency_ns=%0d",
                 checks, decisions, max_latency);
        $finish;
    end

    initial begin
        #65_000_000;
        $fatal(1, "simulation watchdog");
    end
endmodule
