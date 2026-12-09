`timescale 1ns/1ps

module an706_nominal_tb;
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
    int replay_rows;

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


    task automatic step;
        @(negedge clk);
    endtask

    task automatic apply(input logic [4:0] enable, input int version);
        channel_enable = enable;
        config_version = version;
        config_apply = 1;
        step();
        config_apply = 0;
        if (config_rejected) $fatal(1, "Configuration rejected");
    endtask

    task automatic calibrate(input int version, input int previous_version, input int base);
        int previous_bias[0:2];
        foreach (previous_bias[k]) previous_bias[k] = active_bias_q16[k];
        config_version = version;
        cal_start = 1;
        step();
        cal_start = 0;
        for (int n=1; n<=1024; n++) begin
            // Alternate adjacent codes to verify exact fractional Q16 means.
            for (int k=0; k<3; k++) raw_code[k] = 16'(base + 10*k + (n % 2));
            sample_id += 500;
            sample_tick += 5000;
            sample_strobe = 1;
            step();
            if (cal_count != n || cal_busy != (n < 1024) || cal_done != (n == 1024))
                $fatal(1, "Unexpected calibration progress at version %0d sample %0d", version, n);
            for (int k=0; k<3; k++) begin
                if (active_version[k] != (n == 1024 ? version : previous_version) ||
                    active_bias_q16[k] != (n == 1024 ? ((base + 10*k) << 16) + 32768 : previous_bias[k]))
                    $fatal(1, "Non-atomic active phase update at version %0d sample %0d lane %0d",version,n,k);
            end
            if (active_version[3] != 7 || active_version[4] != 7 ||
                active_bias_q16[3] != 65536 || active_bias_q16[4] != 131072)
                $fatal(1, "Independent Idc/Vdc configuration changed");
        end
        sample_strobe = 0;
        repeat (4) step();
        $display("AN706_CAL_FIXTURE_PASS version=%0d samples=%0d",version,cal_count);
    endtask

    initial begin
        int replay_file, scanned;
        int expected[0:2];
        int expected_sum;
        sample_strobe=0; raw_valid=1; config_apply=0; cal_start=0; cal_abort=0; cal_clear=0; zero_current=1;
        sample_id=0; sample_tick=0; config_version=0; channel_enable=0;
        raw_code='{default:0};
        bias_seed_q16='{711154598,710853001,711862256,0,0};
        gain_seed_q24='{58182,58182,58182,0,0};
        repeat (2) step();
        reset=0;
        apply(5'h07, 1);
        replay_file = $fopen("e3_vectors.txt","r");
        if (!replay_file) $fatal(1,"Missing E3 vectors");
        while (!$feof(replay_file)) begin
            scanned = $fscanf(replay_file,"%d %d %d %d %d %d %d",
                raw_code[0],raw_code[1],raw_code[2],expected[0],expected[1],expected[2],expected_sum);
            if (scanned != 7) break;
            sample_id += 500; sample_tick += 5000;
            sample_strobe=1;
            step();
            sample_strobe=0;
            repeat (2) step();
            if (!result_strobe || result_id != sample_id || result_tick != sample_tick || phase_valid != 7 ||
                idc_valid || vdc_valid || foc_valid || i_sum_q24 != 64'(expected_sum))
                $fatal(1,"E3 result identity, sum or validity mismatch at row %0d",replay_rows);
            for (int k=0; k<3; k++)
                if (current_q24[k] != expected[k] || result_version[k] != 1)
                    $fatal(1,"E3 Q24/version mismatch at row %0d lane %0d",replay_rows,k);
            replay_rows++;
        end
        $fclose(replay_file);
        if (replay_rows != 3165) $fatal(1,"Missing E3 frames");

        // Change only phase A polarity. The offset stays in raw-code coordinates.
        bias_seed_q16='{6553600,13107200,19660800,0,0};
        gain_seed_q24[0]=-58182;
        apply(5'h07, 2);
        raw_code='{101,201,301,0,0};
        sample_strobe=1; step(); sample_strobe=0;
        repeat (2) step();
        if (!result_strobe || phase_valid!=7 || idc_valid || vdc_valid || foc_valid ||
            current_q24[0]!=-58182 || current_q24[1]!=58182 || current_q24[2]!=58182 ||
            i_sum_q24!=58182 || active_bias_q16[0]!=6553600 || result_version[0]!=2)
            $fatal(1,"Signed gain altered offset or phase mapping");
        $display("AN706_SIGNED_GAIN_PASS");

        // Seed independent Idc and Vdc using known parameters to prove preservation.
        bias_seed_q16[3]=65536; bias_seed_q16[4]=131072;
        gain_seed_q24[3]=58182; gain_seed_q24[4]=51200;
        apply(5'h1f, 7);
        calibrate(19, 7, 10840);
        calibrate(20, 19, 10850);

        config_version=21; cal_start=1; step(); cal_start=0;
        cal_abort=1; step(); cal_abort=0;
        if (cal_busy || active_version[0] != 20) $fatal(1,"Abort affected active configuration");
        cal_clear=1; step(); cal_clear=0;
        sample_strobe=1; step(); sample_strobe=0;
        repeat (2) step();
        if (phase_valid || idc_valid || vdc_valid || cal_busy) $fatal(1,"Clear left active conversion");
        $display("AN706_NOMINAL_RTL_PASS replay=%0d calibration_windows=2",replay_rows);
        $finish;
    end
endmodule
