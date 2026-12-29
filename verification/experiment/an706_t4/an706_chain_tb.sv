`timescale 1ns/1ps
// AXI master stands in for the PS. The complete board RTL uses the real ADC model.
module an706_chain_tb #(parameter bit CAL_ONLY=0, parameter int CONTINUOUS_FRAMES=0, parameter bit ENCODER_REVERSE=0, parameter bit T11=0, parameter bit MBDL4=0, parameter bit REPLAY=0, parameter int E3=0);
    localparam [31:0] START_COUNT = 27000;
    localparam signed [63:0] TURN_Q32 = 64'sh6487ed511;
    localparam [31:0] REFERENCE_ID = 32'd4194304, REFERENCE_IQ = -32'd1677722;
    localparam [31:0] OMEGA = 32'd2097152;
    reg clk=0, pwm_clk=0;
    always #10 clk=~clk;
    initial begin #5; forever #5 pwm_clk=~pwm_clk; end
    reg rst_n=0, locked=0, erri_n=1, erru_n=1;
    logic abz_b=0, abz_z=0;
    logic [31:0] expected_qep_count=START_COUNT;
    wire irq, p0, frame_publish, fast_fault, invalidate, inhibit, ref_valid, armed, ctrl_enable;
    wire [31:0] p0_id;
    wire [287:0] frame;
    wire [255:0] active_ref;
    wire pwm_stop, pwm_enable, drive_rel, drive_en, ctrl_pin, f_reset_n, adc_clock, anchor;
    wire auto_valid, auto_ready, auto_inhibit, auto_online;
    wire [38:0] auto_compare;
    wire [31:0] auto_seq, applied_seq;
    wire [2:0] high, low, j16_high, j16_low;

    reg [11:0] adc_addr=0, rt_addr=0, rt_read_addr=0;
    reg [11:0] diag_addr=0;
    reg diag_arvalid=0;
    wire diag_arready, diag_rvalid;
    wire [1:0] diag_rresp;
    wire [31:0] diag_rdata;
    reg [31:0] adc_wdata=0, rt_wdata=0;
    reg [3:0] rt_wstrb=4'hf;
    reg adc_awvalid=0, adc_wvalid=0, rt_awvalid=0, rt_wvalid=0, rt_arvalid=0;
    wire adc_awready, adc_wready, adc_bvalid, rt_awready, rt_wready, rt_bvalid, rt_arready, rt_rvalid;
    wire [1:0] adc_bresp, rt_bresp, rt_rresp;
    wire [31:0] rt_rdata;

    wire adc_reset, adc_cs, adc_rd, adc_busy, adc_first, ps_revoke, calibration_blocked;
    wire [15:0] adc_db;
    logic [127:0] stimulus = {16'h8888,16'h7777,16'h6666,16'd15729,16'h7fff,16'hffec,16'hffc4,16'd100};
    logic no_busy = 0;
    ad7606_model converter (
        .convst_i(adc_clock),.reset_i(adc_reset),.cs_n_i(adc_cs),.rd_n_i(adc_rd),
        .words_i(stimulus),.busy_rise_ns_i(32'd41),.conversion_ns_i(32'd4358),.access_ns_i(32'd37),
        .no_busy_i(no_busy),.no_busy_fall_i(1'b0),.force_busy_i(1'b0),
        .bad_first_i(1'b0),.interrupt_read_i(1'b0),.busy_o(adc_busy),.first_o(adc_first),.db_o(adc_db));
    wire [7:0] drive_status;
    wire [322:0] e4_frame;
    wire ch5_relay;
    bit unload = 0, cal_replay = 0;
`ifdef E4_CONTROL
    localparam bit E4=1;
    localparam int U_Q24=`E4_U_Q24;
    localparam int TRIP=`E4_I_TRIP_Q24, HASH=`MC_HASH;
`else
    localparam bit E4=0;
    localparam int U_Q24=51200, TRIP=0, HASH=0;
`endif
    wire [31:0] mechanical_zero;
    ax03c_an706_observer #(.T11_PREVIEW(T11),.MBDL4(MBDL4),.ADC_POWER_WAIT_CYCLES(50),
        .CAL_WINDOW_FRAMES((CAL_ONLY || MBDL4) ? 2048 : 4),
        .SAMPLE_ID_INITIAL(32'hfffffe0c),.ENCODER_INITIAL_COUNT(START_COUNT),.ENCODER_REVERSE(ENCODER_REVERSE)) adc (
        .s_axi_aclk(clk), .s_axi_aresetn(rst_n),
        .mechanical_zero_i(mechanical_zero),.drive_status_o(drive_status),.adc_db_i(adc_db),.adc_busy_i(adc_busy),.adc_first_i(adc_first),.adc_convst_o(adc_clock),
        .adc_reset_o(adc_reset),.adc_cs_n_o(adc_cs),.adc_rd_n_o(adc_rd),.adc_os_o(),
        .abz_a_i(1'b0), .abz_b_i(abz_b), .abz_z_i(abz_z), .pwm_anchor_o(anchor),
        .ax04b_ps_revoke_i(ps_revoke),
        .ax04b_calibration_blocked_i(calibration_blocked),
        .auto_valid_o(auto_valid), .auto_compare_o(auto_compare), .auto_seq_o(auto_seq), .auto_inhibit_o(auto_inhibit),
        .auto_ready_i(auto_ready), .auto_online_i(auto_online), .auto_applied_seq_i(applied_seq),
        .ax04b_locked_i(locked), .ax04b_erri_n_i(erri_n), .ax04b_erru_n_i(erru_n),
        .ax04b_ctrl_enable_i(ctrl_enable), .ax04b_ref_valid_i(ref_valid), .ax04b_inhibit_i(inhibit),
        .ax04b_reference_i(active_ref), .ax04b_p0_o(p0), .ax04b_frame_o(frame_publish), .ax04b_fault_o(fast_fault),
        .ax04b_invalidate_o(invalidate), .ax04b_p0_id_o(p0_id), .ax04b_frame_data_o(frame), .e4_frame_o(e4_frame),
        .ch5_relay_i(ch5_relay),
        .ax04b_pwm_stop_o(pwm_stop), .ax04b_pwm_enable_o(pwm_enable), .ax04b_ctrl_enable_o(ctrl_pin),
        .ax04b_relcon_o(drive_rel), .ax04b_encon_o(drive_en), .ax04b_f_reset_n_o(f_reset_n),
        .s_axi_awaddr(adc_addr), .s_axi_awprot(3'd0), .s_axi_awvalid(adc_awvalid), .s_axi_awready(adc_awready),
        .s_axi_wdata(adc_wdata), .s_axi_wstrb(4'hf), .s_axi_wvalid(adc_wvalid), .s_axi_wready(adc_wready),
        .s_axi_bvalid(adc_bvalid), .s_axi_bready(1'b1), .s_axi_bresp(adc_bresp),
        .s_axi_araddr(diag_addr), .s_axi_arvalid(diag_arvalid), .s_axi_arready(diag_arready),
        .s_axi_rdata(diag_rdata), .s_axi_rvalid(diag_rvalid), .s_axi_rresp(diag_rresp),
        .s_axi_arprot(3'd0), .s_axi_rready(1'b1));

    wire e3_pulse, e3_rel, e3_en, e3_reset_n;
    ax04b_realtime_axi #(.SELFTEST(0), .AN706_PROFILE(1),.MBDL4(MBDL4 || E3!=0),.E3_PROFILE(E3),
        .E4_BUS_GAIN(U_Q24),.E4_THRESHOLD(TRIP),.E4_HASH(HASH)) realtime_axi (
        .e4_frame_i(e4_frame), .ch5_relay_o(ch5_relay),
        .e3_pulse_o(e3_pulse), .e3_buffer_active_i(ctrl_pin),
        .e3_relcon_o(e3_rel), .e3_encon_o(e3_en), .e3_reset_n_o(e3_reset_n),
        .mechanical_zero_o(mechanical_zero),.drive_status_i(drive_status),
        .s_axi_aclk(clk), .s_axi_aresetn(rst_n),
        .frame_publish_i(frame_publish), .frame_data_i(frame), .p0_i(p0), .p0_sample_id_i(p0_id),
        .fast_fault_i(fast_fault), .invalidate_i(invalidate), .ps_revoke_o(ps_revoke), .irq_o(irq), .active_reference_o(active_ref),
        .calibration_blocked_o(calibration_blocked),
        .active_valid_o(ref_valid), .inhibit_o(inhibit), .armed_o(armed), .ctrl_enable_o(ctrl_enable),
        .s_axi_awaddr(rt_addr), .s_axi_awprot(3'd0), .s_axi_awvalid(rt_awvalid), .s_axi_awready(rt_awready),
        .s_axi_wdata(rt_wdata), .s_axi_wstrb(rt_wstrb), .s_axi_wvalid(rt_wvalid), .s_axi_wready(rt_wready),
        .s_axi_bvalid(rt_bvalid), .s_axi_bready(1'b1), .s_axi_bresp(rt_bresp),
        .s_axi_araddr(rt_read_addr), .s_axi_arprot(3'd0), .s_axi_arvalid(rt_arvalid), .s_axi_arready(rt_arready),
        .s_axi_rdata(rt_rdata), .s_axi_rvalid(rt_rvalid), .s_axi_rresp(rt_rresp), .s_axi_rready(1'b1));

    pwm_config_bridge #(.AUTO_FOC(1)) bridge (
        .s_axi_aclk(clk), .s_axi_aresetn(rst_n), .pwm_clk(pwm_clk), .locked(locked), .adc_anchor(anchor),
        .fast_inhibit(pwm_stop), .j16_output_enable_i(pwm_enable), .j16_high_o(j16_high), .j16_low_o(j16_low),
        .auto_valid_i(auto_valid), .auto_compare_i(auto_compare), .auto_seq_i(auto_seq), .auto_inhibit_i(auto_inhibit),
        .auto_ready_o(auto_ready), .auto_applied_seq_o(applied_seq), .auto_online_o(auto_online), .high_o(high), .low_o(low),
        .s_axi_awaddr(12'd0), .s_axi_awprot(3'd0), .s_axi_awvalid(1'b0), .s_axi_wdata(32'd0),
        .s_axi_wstrb(4'hf), .s_axi_wvalid(1'b0), .s_axi_bready(1'b1),
        .s_axi_araddr(12'd0), .s_axi_arprot(3'd0), .s_axi_arvalid(1'b0), .s_axi_rready(1'b1));

    localparam signed [31:0] GAIN_I = 32'sd58182;
    localparam [31:0] GAIN_V = U_Q24;
    int checks=0, slots=0, phase=0, irq_count=0, good_count=0, bad_count=0;
    int captures=0, adoptions=0, result_count=0, retirements=0, trials=0, stream;
    logic [31:0] sample_id, sequence_number, version=0, quality, actual_word;
    logic [31:0] sampled_count;
    logic [63:0] sample_tick;
    logic [223:0] references[0:29];
    int window_index=-1;
    initial if(REPLAY) $readmemh("windows.hex", references);
    logic previous_applied=0, first_valley=0, first_pulse=0;
    int starts_seen=0;
    logic [2:0] seen_h=0, seen_l=0, last_h=0, last_l=0, checked_h=0, checked_l=0;
    int off_ticks[3];
    realtime sample_at;
    string stage="startup";

    task automatic check(input logic good, input string detail);
        if (good !== 1'b1) $fatal(1, "AN706_CHAIN_FAIL %s stage=%s t=%0t phase=%0d",detail,stage,$time,phase);
        checks++;
    endtask

    task automatic record_event(input string event_name, input int edge_phase, input logic qualified);
        $fdisplay(stream,"%s,%s,%0d,%0d,%0d,%0d",stage,event_name,slots,sample_id,edge_phase,qualified);
    endtask

    function automatic [12:0] comparison(input logic [31:0] duty);
        logic [63:0] scaled;
        if(duty>=32'h40000000) return 13'd5000;
        scaled=64'(duty)*5000+64'd536870912;
        return scaled[42:30];
    endfunction

    function automatic signed [63:0] encoder_theta(input logic [31:0] count);
        int unsigned phase_count;
        phase_count=count % 30000;
        if (ENCODER_REVERSE && phase_count!=0) phase_count=30000-phase_count;
        return (64'(phase_count)*64'sd943231700270+64'sd524288) >>> 20;
    endfunction

    function automatic logic [31:0] bus_q24(input logic signed [15:0] code,
            input logic signed [31:0] bias_q16,gain_q24);
        logic signed [63:0] product;
        product=($signed(code)*64'sd65536-$signed(bias_q16))*$signed(gain_q24);
        return product[47:16] + (product[15] && (product[16] || |product[14:0]));
    endfunction

    function automatic signed [39:0] biased_theta(input logic [31:0] count);
        logic signed [63:0] theta;
        theta=encoder_theta(count)+64'sh1_0000_0000;
        return 40'(theta>=TURN_Q32 ? theta-TURN_Q32 : theta);
    endfunction

    always @(posedge clk) if (rst_n && !E3) begin
        if (p0) begin
            if (slots>0) check(phase==4999 && p0_id-sample_id==32'd500 &&
                adc.tick-sample_tick==64'd5000 && irq_count==slots,"one fixed IRQ per frame, +500/5000 including wrap");
            slots++;
            phase=0;
            sample_id=p0_id;
            sample_tick=adc.tick;
            sampled_count=expected_qep_count;
            sample_at=$realtime;
            record_event("P0",phase,ref_valid);
        end else phase++;
        if (adc.raw_strobe && adc.raw_valid && !cal_replay) begin
            check(phase==272 && adc.raw_id==sample_id && adc.raw_tick==sample_tick,
                "P271 raw bank consumed at P272");
            check(adc.raw_words===converter.sampled,"all eight simultaneous words");
            record_event("RAW_PUBLISHED",phase-1,1);
            record_event("PREPROCESS_IN",phase,1);
        end
        if (adc.result_strobe && adc.raw_valid && !cal_replay) begin
            check(phase==275,"P274 generated result retired at P275");
            retirements++;
            record_event("PREPROCESS_OUT",phase-1,adc.foc_valid);
            record_event("RETIRE",phase,adc.foc_valid);
        end
        if (frame_publish) begin
            check(phase==300 && frame[31:0]==sample_id && frame[95:32]==sample_tick &&
                frame[127:96]==sampled_count,"P300 IRQ carries P0 count/id/tick");
            irq_count++;
            if (&frame[163:160]) good_count++; else bad_count++;
            record_event("IRQ",phase,&frame[163:160]);
            #0.001;
            check(irq,"level IRQ on valid and invalid frame");
        end
        if (adc.join_event) begin
            check(phase==334 && adc.angle_strobe,"same-slot generated angle join at P334");
            record_event("JOIN",phase,adc.frame_good && adc.angle_valid);
        end
        if (adc.controller.tracking && adc.controller.sample_age==350) begin
            #0.001;
            check(phase==351 && adc.controller.capture_id==sample_id &&
                adc.controller.capture_tick==sample_tick,"frozen phase and identity");
            record_event("FOC_FREEZE",phase,adc.controller.capture_valid);
            if (adc.controller.capture_valid) begin
                captures++;
                if (E4) check(adc.controller.foc_ia==-$signed(converter.sampled[15:0])*GAIN_I &&
                      adc.controller.foc_ib==-$signed(converter.sampled[31:16])*GAIN_I &&
                      adc.controller.foc_ic==-$signed(converter.sampled[47:32])*GAIN_I,
                      "E4 three synchronous signed samples");
                else check(adc.controller.foc_ia==100*GAIN_I && adc.controller.foc_ib==-60*GAIN_I &&
                      adc.controller.foc_ic==-20*GAIN_I,"three distinct physical current codes, C not reconstructed");
                check(adc.controller.foc_vdc==bus_q24(converter.sampled[79:64],
                    E4 ? adc.bus_bias : 0,E4 ? adc.bus_gain : GAIN_V),
                    "measured same-frame Vdc reaches FOC");
                check(!adc.measured_idc_valid && adc.measured_phase_valid==3'b111,
                    "Idc saturation remains observation-only");
                if (REPLAY) begin
                    check(adc.controller.foc_theta<=2 || adc.controller.foc_theta>=TURN_Q32-2,
                        "fixed and aligned encoder angles coincide");
                    check(adc.controller.foc_id==active_ref[31:0] && adc.controller.foc_iq==active_ref[63:32],
                        "generated C dq through AXI");
                end else if (E4 && active_ref[202]) begin
                    check(adc.controller.foc_theta==active_ref[167:128] && adc.controller.foc_omega==0,
                          "declared fixed test angle, omega zero");
                end else check(adc.controller.foc_theta == (active_ref[192] ? 40'd0 : biased_theta(MBDL4 ? sampled_count-7500 : sampled_count)),
                    "sampled QEP with adopted angle choice and bias");
            end else check(adc.controller.foc_pi && adc.controller.foc_vdc==0 &&
                           adc.controller.core_vdc==32'd201326592,"inert invalid FOC calculation");
        end
        if (adc.controller.foc_result_pulse) begin
            check(phase==667 && !adc.controller.hold_violation,"FOC result at P667 and held inputs");
            result_count++;
            record_event("FOC_OUT",phase,adc.controller.capture_valid && !adc.controller.frame_cancelled);
        end
        if (adc.controller.waiting_applied && applied_seq==sample_id) begin
            check(phase>=2500 && phase<=2504,"PWM return window");
            record_event("PWM_RETURN",phase,1);
        end
        if (realtime_axi.accept_commit) record_event("COMMIT_ACCEPT",phase,1);
        check(ps_revoke == (realtime_axi.word_write &&
            ((realtime_axi.awaddr==12'h084 && (realtime_axi.wdata==1 || (MBDL4 && realtime_axi.wdata==8))) ||
             (realtime_axi.awaddr==12'h090 && realtime_axi.wdata==0 && ctrl_enable))),
            "predecode preserves the STOP/IO-disable revoke cycle");
    end

    always @(posedge pwm_clk) if (!E3) begin
        #0.001;
        if (rst_n) begin
            if (MBDL4) begin
                check(!drive_en || drive_rel,"EN requires REL");
                check(!pwm_enable || (drive_en && armed && !pwm_stop && f_reset_n && !auto_inhibit),
                    "PWM requires applied stages, no fault, fresh FOC");
                check({j16_high,j16_low}===(pwm_enable ? {high,low} : 6'b0),"pin gate");
                if (!pwm_enable) begin
                    last_h=0; last_l=0;
                    first_valley=0; first_pulse=0;
                end else begin
                    if (bridge.applied && !previous_applied) first_valley=1;
                    if (!first_pulse && (|{j16_high,j16_low})) begin
                        check(first_valley && bridge.phase==100,"first pulse after valley and fresh dead time");
                        check((j16_high|j16_low)==7,"all phases begin together");
                        first_pulse=1;
                        starts_seen++;
                        $display("FIRST_PULSE %s phase=%0d",stage,bridge.phase);
                    end
                    seen_h |= j16_high;
                    seen_l |= j16_low;
                    for(int leg=0;leg<3;leg++) begin
                        if (j16_high[leg] || j16_low[leg]) begin
                            if ((last_h[leg] && j16_low[leg]) || (last_l[leg] && j16_high[leg])) begin
                                check(off_ticks[leg]==100,"100 blank PWM clocks on each commutation");
                                checked_h[leg] |= j16_high[leg];
                                checked_l[leg] |= j16_low[leg];
                            end
                            off_ticks[leg]=0;
                            last_h[leg]=j16_high[leg]; last_l[leg]=j16_low[leg];
                        end else if (last_h[leg] || last_l[leg]) off_ticks[leg]++;
                    end
                end
                check(f_reset_n || !(pwm_enable || drive_en || drive_rel || armed),"reset interlock");
            end else check({j16_high,j16_low,pwm_enable,drive_rel,drive_en,f_reset_n}==10'b0000000001,
                "physical outputs hard-disabled, driver reset idle");
            check((high & low)==0,"internal complementary PWM");
            if (bridge.applied && !previous_applied) begin
                check(bridge.phase==0 && bridge.active_seq==sample_id &&
                    $realtime-sample_at>=49999.9 && $realtime-sample_at<=50000.1,"PWM actual P2500 valley");
                check(bridge.active_compare=={comparison(adc.controller.core_dw),
                    comparison(adc.controller.core_dv),comparison(adc.controller.core_du)},"same-frame duty map");
                adoptions++;
                record_event("PWM_APPLY",2500,1);
            end
        end
        previous_applied=bridge.applied;
    end

    task automatic drive_write(input bit rt,input logic [11:0] address,input logic [31:0] value);
        if (rt) begin
            check(rt_awready && rt_wready,"realtime AXI writer ready");
            rt_addr=address; rt_wdata=value; rt_awvalid=1; rt_wvalid=1;
        end else begin
            check(adc_awready && adc_wready,"ADC AXI writer ready");
            adc_addr=address; adc_wdata=value; adc_awvalid=1; adc_wvalid=1;
        end
        @(negedge clk);
        adc_awvalid=0; adc_wvalid=0; rt_awvalid=0; rt_wvalid=0;
        if (rt) begin wait(rt_bvalid); check(rt_bresp==0,"realtime AXI write response"); end
        else begin wait(adc_bvalid); check(adc_bresp==0,"ADC AXI write response"); end
        repeat(2) @(negedge clk);
    endtask

    task automatic put(input bit rt,input logic [11:0] address,input logic [31:0] value);
        @(negedge clk);
        drive_write(rt,address,value);
    endtask

    task automatic split_revoke(input bit aw_first, input bit full, input bit stop);
        put(1,'h90,1);
        @(negedge clk);
        rt_addr=stop ? 'h84 : 'h90;
        rt_wdata=stop ? 32'd1 : 32'd0;
        rt_wstrb=full ? 4'hf : 4'h1;
        rt_awvalid=aw_first;
        rt_wvalid=!aw_first;
        @(negedge clk);
        rt_awvalid=0;
        rt_wvalid=0;
        repeat(3) begin
            check(!ps_revoke && ctrl_enable,"single AXI channel cannot revoke");
            @(negedge clk);
        end
        rt_awvalid=!aw_first;
        rt_wvalid=aw_first;
        @(negedge clk);
        rt_awvalid=0;
        rt_wvalid=0;
        check(ps_revoke==full,"complete AW/W handshake preserves exact full-word revoke");
        @(negedge clk);
        check(rt_bvalid && rt_bresp==(full ? 2'b00 : 2'b10) && ctrl_enable!=full,
            "STOP and IO disable apply at original write beat; partial write rejected");
        rt_wstrb=4'hf;
        repeat(2) @(negedge clk);
    endtask

    task automatic at_phase(input int edge_phase);
        do @(negedge clk); while (adc.phase != edge_phase);
    endtask

    task automatic put_at(input int edge_phase,input bit rt,input logic [11:0] address,input logic [31:0] value);
        at_phase(edge_phase-1);
        drive_write(rt,address,value);
    endtask

    task automatic read_rt(input logic [11:0] address,output logic [31:0] value);
        @(negedge clk);
        check(rt_arready,"realtime AXI reader ready");
        rt_read_addr=address; rt_arvalid=1;
        @(negedge clk);
        rt_arvalid=0;
        check(rt_rvalid && rt_rresp==0,"realtime AXI read response");
        value=rt_rdata;
    endtask

    task automatic read_diag(input logic [11:0] address,output logic [31:0] value);
        @(negedge clk);
        diag_addr=address; diag_arvalid=1;
        #0.001;
        while (!diag_arready) @(negedge clk);
        @(negedge clk);
        diag_arvalid=0;
        if (E4 && (address==0 || address[11])) @(negedge clk);
        check(diag_rvalid && diag_rresp==0,"diagnostic AXI read response");
        value=diag_rdata;
    endtask

    task automatic verify_diagnostics(input logic [31:0] expected_measured,expected_used);
        at_phase(2511);
        read_diag('h00,actual_word);
        read_diag('h04,actual_word);
        check(actual_word==32'h41374301,"AN706 epoch");
        read_diag('h0c,actual_word);
        check(actual_word==32'h41374331,"AN706 snapshot magic");
        read_diag('h14,actual_word);
        check(actual_word[7:0]==8'hf7,"valid phase/sum/Vdc and observation-only invalid Idc");
        read_diag('h18,actual_word);
        check(actual_word==sample_id,"published diagnostic bank identity");
        read_diag('h44,actual_word);
        check(actual_word==expected_measured,"diagnostic measurement Vdc");
        read_diag('he8,actual_word);
        check(actual_word==expected_used,"diagnostic Vdc used at FOC freeze");
        read_diag('h148,actual_word);
    endtask

    task automatic receive_frame;
        logic [31:0] id, lo, hi;
        wait(irq);
        read_rt('h10,sequence_number);
        read_rt('h30,id);
        read_rt('h34,lo);
        read_rt('h38,hi);
        read_rt('h44,quality);
        check(id==sample_id && {hi,lo}==sample_tick,"PS sees frozen sample through AXI");
    endtask

    task automatic receive_good;
        receive_frame();
        while (!(&quality[3:0])) begin
            put(1,'h80,sequence_number);
            receive_frame();
        end
    endtask

    task automatic submit(input logic [31:0] flags,input int commit_phase=0,input int expected=1);
        version++;
        put(1,'h88,sample_id+500);
        if (REPLAY && window_index>=0) begin
            check(!$isunknown(references[window_index]),"complete C payload");
            for(int i=0;i<7;i++) put(1,12'(12'ha0+4*i),references[window_index][32*i+:32]);
            window_index=-1;
        end else begin
        put(1,'ha0,unload ? 0 : REFERENCE_ID); put(1,'ha4,unload ? 0 : REFERENCE_IQ);
        put(1,'ha8,OMEGA); put(1,'hac,0); put(1,'hb0,0); put(1,'hb4,1);
        put(1,'hb8,flags);
        end
        put(1,'hbc,version);
        if (commit_phase==0) put(1,'h8c,32'h434f4d4d);
        else put_at(commit_phase,1,'h8c,32'h434f4d4d);
        read_rt('h28,actual_word);
        check(actual_word==expected,$sformatf("COMMIT receipt got %0d expected %0d",actual_word,expected));
    endtask

    task automatic arm_next(input int deadline=0,input logic [31:0] flags=32'h0a,input int vdc_code=-1);
        logic [31:0] next_target;
        receive_good();
        // If the old reference is about to expire during this AXI transaction,
        // allow the watchdog to expire before attempting a fresh arm.
        if (realtime_axi.accepted_seen && realtime_axi.ref_age>=realtime_axi.REF_LIMIT-100)
            wait(realtime_axi.watchdog);
        if (realtime_axi.watchdog) begin
            submit(32'h04);
            put(1,'h80,sequence_number);
            receive_good();
        end
        put(1,'h84,2); put(1,'h84,4);
        check(armed && !inhibit,"fresh frame authorizes explicit CLEAR and ARM");
        next_target=sample_id+500;
        submit(flags,deadline);
        put(1,'h80,sequence_number);
        if (vdc_code>=0) stimulus[79:64]=16'(vdc_code);
        wait(p0 && p0_id==next_target);
        @(posedge clk); #0.001;
        check(ref_valid && active_ref[255:224]==version,"queued reference applies on next P0");
        record_event("REF_ADOPT",0,1);
    endtask

    task automatic configure_adc;
        for (int k=0;k<5;k++) begin
            put(0,12'(12'h100+4*k),0);
            put(0,12'(12'h114+4*k),k==4 ? GAIN_V : GAIN_I);
        end
        put(0,'h128,31); put(0,'h12c,7); put(0,'h130,1);
    endtask

    task automatic verify_continuous;
        logic [63:0] first_tick;
        logic [31:0] first_id;
        stage="continuous_control";
        arm_next(4984,32'h0b);
        for (int i=0; i<CONTINUOUS_FRAMES; i++) begin
            receive_frame();
            if (i==0) begin first_tick=sample_tick; first_id=sample_id; end
            check(quality[3:0]==4'hf && sample_tick==first_tick+64'(5000*i) &&
                sample_id==first_id+32'(500*i),"every consecutive IRQ qualifies");
            submit(32'h0b);
            put(1,'h80,sequence_number);
            at_phase(2506);
            check(adoptions==i+1 && captures==i+1 && bridge.active_seq==sample_id,
                "every same-frame result reaches the internal PWM valley");
            stimulus[79:64]=(i & 1) ? 16'd15729 : 16'd10486;
        end
        put(1,'h84,1);
        check(pwm_stop && !armed,"STOP after continuous run");
        $display("AN706_CONTINUOUS PASS consecutive=%0d captures=%0d pwm=%0d checks=%0d",
            CONTINUOUS_FRAMES,captures,adoptions,checks);
        $fclose(stream);
        $finish;
    endtask

    task automatic verify_no_adopt(input int count_before);
        at_phase(2506);
        check(adoptions==count_before && !armed && !ref_valid,"revoked frame cannot reach the PWM valley");
    endtask

    task automatic read_fault_frame(input logic [3:0] expected_fault);
        receive_frame();
        read_rt('h50,actual_word);
        check(actual_word=={28'd0,expected_fault} && !quality[1],
            "fault word distinguishes synchronized inputs from aggregate inhibit");
        put(1,'h80,sequence_number);
    endtask

    task automatic no_power_calibration;
        logic [63:0] first_tick;
        stage="no_power_calibration";
        stimulus[79:48]={16'd0,16'd15};
        put(0,'h12c,19);
        put(0,'h130,2);
        check(!ctrl_enable && adc.cal_busy && adc.cal_permit && pwm_stop,
            "explicit START allowed while both feedback pins are low and buffer is off");
        for (int frame_idx=1; frame_idx<=1024; frame_idx++) begin
            receive_frame();
            if (frame_idx==1) first_tick=sample_tick;
            check(sample_tick-first_tick==64'(frame_idx-1)*5000 &&
                  adc.cal_count==frame_idx && !quality[1] && !calibration_blocked && pwm_stop,
                "one zero-flow contribution per 100 us slot with no control permission");
            put(1,'h80,sequence_number);
            at_phase(2511);
            read_diag('h00,actual_word);
            read_diag('h14,actual_word);
            check(actual_word[5:0]==6'h18 && actual_word[17]==(frame_idx==1024),
                "zero-flow calibration suppresses phase currents and preserves independent Idc and valid 0 V");
            read_diag('h148,actual_word);
        end
        check(adc.cal_done_seen && !adc.cal_busy && !adc.cal_permit && !adc.cal_timed_out,
            "1024 samples finish and consume the explicit permission");
        read_fault_frame(4'b0100);
        at_phase(2511);
        read_diag('h00,actual_word);
        read_diag('h14,actual_word);
        check(actual_word[5:0]==6'h3f && actual_word[17],"all channels qualify after calibration while in fault");
        for (int lane=0; lane<3; lane++) begin
            read_diag(12'(12'h34+lane*4),actual_word);
            check(actual_word==0,"applied bias removes each phase independently");
            read_diag(12'(12'h94+lane*4),actual_word);
            case (lane)
                0: check(actual_word==32'd6553600,"phase A active bias");
                1: check(actual_word== -32'd3932160,"phase B active bias");
                2: check(actual_word== -32'd1310720,"phase C active bias");
            endcase
        end
        read_diag('ha8,actual_word);
        check(actual_word==19,"phase A active version");
        read_diag('h140,actual_word);
        check(actual_word==19,"phase C active version");
        read_diag('h144,actual_word);
        check(actual_word==7,"calibration preserves Idc version");
        read_diag('h148,actual_word);
        check(actual_word==7 && adoptions==0 && captures==0,"calibration preserves Vdc configuration and veto");
        $display("AN706_CALIBRATION PASS frames=1024 period_ticks=5000 slot_count=%0d checked=%0d",slots,checks);
        $fclose(stream);
        $finish;
    endtask

    task automatic verify_no_power_diagnostics;
        logic [31:0] captured_z_lo;
        stage="no_power_qep_diagnostics";
        stimulus[79:48]={16'd0,16'd15};
        put(1,'h84,1);
        erri_n=0;
        erru_n=0;
        at_phase(22);
        abz_b=1;
        expected_qep_count=START_COUNT+1;
        at_phase(30);
        abz_z=1;
        at_phase(100);
        check(adc.qep_z_seen && adc.qep_z_count==START_COUNT+1 && adc.qep_count==START_COUNT+1,
            "Z records a positive move without resetting position");
        captured_z_lo=adc.qep_z_tick[31:0];
        read_fault_frame(4'b0100);
        at_phase(2511);
        read_diag('h00,actual_word);
        read_diag('h74,actual_word);
        check(actual_word[1:0]==2'b10 && actual_word[23:20]==4'b0100,
            "Z after P0 does not alter this slot and buffer-off marks faults indeterminate");
        read_diag('h14,actual_word);
        check(actual_word[5:0]==6'h3f,"five measurements and phase sum available with power veto");
        read_diag('h148,actual_word);
        at_phase(65);
        abz_b=0;
        expected_qep_count=START_COUNT;
        read_fault_frame(4'b0100);
        at_phase(2511);
        read_diag('h00,actual_word);
        read_diag('h74,actual_word);
        check(actual_word[1:0]==2'b11 && actual_word[19:15]==5'h1f,"Z and active channel mask in diagnostic snapshot");
        read_diag('h78,actual_word);
        check(actual_word==START_COUNT+1 && adc.qep_count==START_COUNT,"reverse motion leaves the latched Z count distinct");
        read_diag('h7c,actual_word);
        check(actual_word==captured_z_lo,"Z tick tied to captured index edge");
        read_diag('h84,actual_word);
        check(actual_word==32'(encoder_theta(START_COUNT+1)),
            "diagnostic encoder angle follows the slot position independently of FOC");
        read_diag('h148,actual_word);

        stage="separate_driver_faults";
        put(1,'h90,1);
        read_fault_frame(4'b1111);
        erru_n=1;
        read_fault_frame(4'b1101);
        erri_n=1;
        erru_n=0;
        read_fault_frame(4'b1110);
        erru_n=1;
        at_phase(290);
        #2; erri_n=0;
        #1; check(pwm_stop,"sub-cycle driver fault is covered by the asynchronous interlock");
        #1; erri_n=1;
        read_fault_frame(4'b1000);

        stage="unified_no_bus";
        put(0,'h128,7);
        put(0,'h12c,27);
        put(0,'h130,1);
        for (int i=0; i<2; i++) begin
            receive_frame();
            check(ctrl_enable && quality[0] && !quality[1] && !armed && pwm_stop,
                "raw encoder path stays available and FOC is vetoed with CH5 off");
            put(1,'h80,sequence_number);
        end
        at_phase(2511);
        read_diag('h00,actual_word);
        read_diag('h14,actual_word);
        check(actual_word[5:0]==6'h27, "three independent phases plus I_sum with Idc/Vdc invalid");
        read_diag('h74,actual_word);
        check(actual_word[1] && actual_word[19:15]==7, "same snapshot has qualified encoder angle and three phases");
        read_diag('h148,actual_word);
        $display("AN706_UNIFIED_FRAME_PASS reverse=%0d mask=0x27 foc=0",ENCODER_REVERSE);

        stage="no_power_cancel";
        put(1,'h84,1);
        put(0,'h130,2);
        check(adc.cal_busy && adc.cal_permit,"explicit no-power zero-flow permission");
        put(0,'h130,4);
        check(!adc.cal_busy && !adc.cal_permit,"ABORT terminates permission");
        put(0,'h130,2);
        put(1,'h84,1);
        check(!adc.cal_busy && !adc.cal_permit && pwm_stop && !armed,"STOP also cancels with the buffer already off");
        $display("AN706_NO_POWER_DQ PASS split_faults=1 z_p0=1 reverse=1 abort_stop=1");
    endtask

    int before_adopt;
    initial if (!E3 && !E4) begin
        stream=$fopen("timing.csv","w");
        if (!stream) $fatal(1,"timing evidence file");
        $fdisplay(stream,"scenario,event,slot,sample_id,phase,qualified");
        repeat(5) @(negedge clk);
        rst_n=1; locked=1;
        if (CAL_ONLY) begin
            erri_n=0;
            erru_n=0;
        end else put(1,'h90,1);
        read_rt('h04,actual_word);
        check(actual_word==3,"AN706 distinct PS profile");
        receive_frame();
        check(!quality[1] && quality[9]==ENCODER_REVERSE,"startup IRQ publishes the encoder direction");
        put(1,'h80,sequence_number);
        configure_adc();
        if (CAL_ONLY) no_power_calibration();
        if (MBDL4) begin
            stage="mbdl4_cal";
`ifdef MC_IQ
            read_rt('h60,actual_word); check(actual_word==`MC_HASH,"PL fingerprint");
            read_rt('h64,actual_word); check(actual_word==`MC_IQ,"Iq limit");
            read_rt('h68,actual_word); check(actual_word==`MC_ID,"Id limit");
`endif
            read_rt(0,actual_word);
            check(actual_word==32'h41584205,"dedicated PL ID");
            put(1,'h5c,REPLAY ? START_COUNT-128 : 7500);
            read_rt('h5c,actual_word);
            check(actual_word==(REPLAY ? START_COUNT-128 : 7500),"shared mechanical zero");
            stimulus[47:0]=0;
            receive_frame();
            check(!quality[1] && !drive_status[5],"no drive before zero calibration");
            put(1,'h80,sequence_number);
            put(0,'h12c,19); put(0,'h130,2);
            repeat(1024) begin
                receive_frame();
                check(!quality[1] && pwm_stop,"zero samples stay inhibited");
                put(1,'h80,sequence_number);
            end
            check(drive_status[5],"zero completed");
            stimulus[47:0]={16'hffec,16'hffc4,16'd100};
            for(int scenario=0;scenario<7;scenario++) begin
                stage=$sformatf("mbdl4_%0d",scenario);
                put(1,'h90,1);
                arm_next(0,32'h8c);
                for(int step=0;step<7;step++) begin
                    receive_frame();
                    read_rt('h58,actual_word);
                    check(actual_word[4:0]==(step==0 ? 16 : step==1 ? 17 : step==2 ? 19 :
                        step==3 ? 23 : 31),"read adopted stage before next command");
                    if(scenario==0 && step==0) begin
                        submit('h3b);
                        put(1,'h80,sequence_number);
                        wait(p0);repeat(6) @(negedge clk);
                        check(!armed && pwm_stop && !drive_rel,"skipped stages trip");
                        break;
                    end
                    if(step==5) begin
                        put(0,'h134,32'h46525354);
                        check(f_reset_n && !drive_status[7] && armed,"reject running driver reset");
                    end
                    if(REPLAY && step>=2) window_index=5*(scenario-1)+step-2;
                    submit(step==0 ? 32'h1c : step==1 ? 32'h3c : 32'h3b);
                    put(1,'h80,sequence_number);
                    at_phase(2506);
                    if(step>=3) begin
                        check(pwm_enable && applied_seq==sample_id,"PWM applied");
                        `ifdef MC_IQ
                        if(step==4) begin
                            at_phase(2511);
                            read_diag('h00,actual_word);
                            read_diag('h14c,actual_word);
                            check(actual_word==adc.raw_dq[31:0],"Ud raw");
                            read_diag('h150,actual_word);
                            check(actual_word==adc.raw_dq[63:32],"Uq raw");
                        end
                        `endif
                        $display("SVPWM id=%d U=%d V=%d W=%d",sample_id,bridge.active_compare[12:0],
                            bridge.active_compare[25:13],bridge.active_compare[38:26]);
                    end
                    stimulus[79:64]=step[0] ? 16'd15729 : 16'd10486;
                end
                case(scenario)
                    1: begin
                        put(1,'h84,8);
                        check(ctrl_enable && !armed && mechanical_zero==(REPLAY ? START_COUNT-128 : 7500),"pause preserves counting");
                    end
                    2: begin erri_n=0; #3; erri_n=1; end
                    3: erru_n=0;
                    4: locked=0;
                    5: begin
                        stimulus[79:64]=0;
                        receive_frame();put(1,'h80,sequence_number);
                        check(!quality[1],"loss of Vdc");
                        stimulus[79:64]=15729;
                    end
                    6: repeat(11000) @(negedge clk);
                endcase
                #1;
                check({drive_rel,drive_en,pwm_enable,j16_high,j16_low}==0,"immediate shutdown");
                $display("OUTPUTS_OFF %s phase=%0d",stage,bridge.phase);
                repeat(5) @(negedge clk);
                erri_n=1;erru_n=1;locked=1;
                repeat(8) @(negedge clk);
                check(!armed && !drive_rel && !pwm_enable,"no restart");
                put(1,'h84,1);
            end
            put(1,'h90,1);
            erri_n=0;
            put(0,'h134,32'h46525354);
            check(!f_reset_n && !armed,"manual reset while stopped");
            repeat(5001) @(negedge clk);
            check(f_reset_n && !armed && !drive_rel,"reset releases without ARM");
            put(0,'h134,32'h46525354);
            check(!f_reset_n,"second manual pulse");
            put(1,'h84,1);
            check(f_reset_n && !armed && !ctrl_pin,"STOP cancels pulse");
            rst_n=0;#1;
            check(!ctrl_pin && !pwm_enable && f_reset_n,"global reset");
            check({seen_h,seen_l,checked_h,checked_l}==12'hfff && adoptions>=24 && starts_seen==6,
                "all six physical pulses and both dead-time directions");
            $display("AN706_MBDL4 PASS checks=%0d adoptions=%0d pins=6 dead_ticks=100",checks,adoptions);
            $fclose(stream);
            $finish;
        end
        if (T11) begin
            stage="t11_preview";
            arm_next(0,32'h8c);
            for (int step=0;step<7;step++) begin
                receive_frame();
                check(quality[3:0]==15,"T11 same-frame measurement");
                submit(step==0 ? 32'h1c : step==1 ? 32'h3c : 32'h3b);
                put(1,'h80,sequence_number);
                at_phase(2506);
                check(adc.drive_intent==(step==0 ? 0 : step==1 ? 1 : step==2 ? 3 : 7),
                    "T11 ordered requests survive P0");
                check(adoptions==(step<3 ? 0 : step-2),"T11 PWM only after both requests");
            end
            erri_n=0; #1;
            check(pwm_stop && adc.drive_intent==0,"T11 fault cancels drive");
            repeat(4) @(negedge clk);
            erri_n=1;
            repeat(8) @(negedge clk);
            check(!armed && pwm_stop && adc.drive_intent==0,"T11 no restart");
            put(1,'h84,1);
            check(!ctrl_enable && !armed && pwm_stop,"T11 STOP");
            $display("AN706_T11 PASS checks=%0d adoptions=%0d",checks,adoptions);
            $fclose(stream);
            $finish;
        end
        if (CONTINUOUS_FRAMES>0) verify_continuous();

        stage="max_adc_and_commit";
        arm_next(4984,32'h0b);
        receive_frame();
        check(quality[1],"valid at P300 with ADC at P271");
        submit(32'h0b);
        put(1,'h80,sequence_number);
        stimulus[79:64]=16'd10486;
        at_phase(2506);
        check(adoptions==1,"first valid PWM");
        verify_diagnostics(15729*GAIN_V,15729*GAIN_V);
        stage="same_frame_32v";
        receive_frame();
        check(quality[1],"next measured Vdc valid");
        submit(32'h0a,4985,2);
        check(adoptions==2,"second internal PWM adoption before late commit");
        put(1,'h80,sequence_number);

        stage="asynchronous_fault_after_offer";
        arm_next();
        at_phase(25);
        abz_b=1;
        expected_qep_count=START_COUNT+1;
        receive_frame();
        check(adc.qep_count==START_COUNT+1 && sampled_count==START_COUNT,
            "physical QEP edge after P0 arrives before IRQ without changing this frame");
        put(1,'h80,sequence_number);
        at_phase(2410);
        check(adc.controller.capture_valid && bridge.pending,"fault arrives after qualified offer, before valley");
        before_adopt=adoptions;
        #2; erri_n=0;
        #1; check(pwm_stop && {high,low}==0,"physical fault before next clock");
        #1; erri_n=1;
        verify_no_adopt(before_adopt);

        stage="valid_zero_vdc";
        arm_next(0,32'h0a,0);
        stimulus[79:64]=16'd10486;
        before_adopt=adoptions;
        receive_frame();
        check(!quality[1] && adc.measured_vdc_valid && adc.measured_vdc==0,"valid zero V measurement is ineligible for FOC");
        submit(32'h04,0,6);
        put(1,'h80,sequence_number);
        verify_no_adopt(before_adopt);
        verify_diagnostics(0,0);

        stage="stale_tick";
        arm_next();
        force adc.result_tick=64'd123;
        before_adopt=adoptions;
        receive_frame();
        check(!quality[1] && !adc.result_seen,"old tick with matching ID cannot be retired");
        release adc.result_tick;
        put(1,'h80,sequence_number);
        verify_no_adopt(before_adopt);

        // For each of the three pipeline edges and the retirement edge,
        // execute every command on a slot with a live adopted reference.
        for (int cmd=0;cmd<5;cmd++) begin
            for (int n=272;n<=275;n++) begin
                stage=$sformatf("revoke_%0d_at_%0d",cmd,n);
                arm_next();
                before_adopt=adoptions;
                if (cmd==4) put_at(n,1,'h84,1);
                else put_at(n-1,0,'h130,32'(1<<cmd));
                receive_frame();
                check(!quality[1] && inhibit,"in-flight qualification revoked before IRQ");
                put(1,'h84,2); put(1,'h84,4);
                check(!armed,"cached IRQ cannot resurrect control");
                put(1,'h80,sequence_number);
                verify_no_adopt(before_adopt);
                if (cmd==3) configure_adc();
                if (cmd==4) put(1,'h90,1);
                trials++;
            end
        end

        stage="stale_id";
        arm_next();
        force adc.result_id=32'd123;
        before_adopt=adoptions;
        receive_frame();
        check(!quality[1] && !adc.result_seen,"old ID with matching tick cannot be retired");
        release adc.result_id;
        put(1,'h80,sequence_number);
        verify_no_adopt(before_adopt);

        stage="calibration_timeout";
        put(0,'h130,2);
        no_busy=1;
        for (int n=0;n<5;n++) begin
            receive_frame();
            check(!quality[1] && !armed,"invalid frame with bounded calibration waiting");
            put(1,'h80,sequence_number);
        end
        check(adc.cal_timed_out && !adc.cal_busy && !adc.cal_permit,"bad-frame calibration expires");
        no_busy=0;
        receive_good();
        put(1,'h84,4);
        check(!armed,"no auto-rearm after calibration timeout");
        put(1,'h80,sequence_number);
        at_phase(2506);
        check(irq_count==slots && trials==20 && captures>=3 && adoptions==2 &&
              result_count==slots && retirements>=20 && good_count>0 && bad_count>=26,"coverage and counts");
        $display("AN706_CHAIN PASS checks=%0d slots=%0d valid=%0d invalid=%0d captures=%0d pwm=%0d revoke=%0d",
            checks,slots,good_count,bad_count,captures,adoptions,trials);
        stage="reset_during_preprocess";
        at_phase(273);
        check(adc.raw_valid && !adc.result_strobe,"reset interrupts an in-flight raw frame");
        rst_n=0;
        abz_b=0;
        expected_qep_count=START_COUNT;
        repeat(3) @(negedge clk);
        check(!p0 && !irq && !ref_valid && !armed && !auto_valid && pwm_stop && !adc.result_seen,
            "reset invalidates both event banks and cancels the PWM request");
        slots=0; irq_count=0;
        rst_n=1;
        receive_frame();
        check(sample_id==32'hfffffe0c && !quality[1] && adoptions==2,
            "first post-reset slot has fresh identity and no control qualification");
        put(1,'h80,sequence_number);
        put(1,'h90,1);
        stage="diagnostic_config_reject";
        put(0,'h128,31);
        put(0,'h130,1);
        at_phase(2511);
        read_diag('h00,actual_word);
        read_diag('h14,actual_word);
        check(actual_word[13] && !actual_word[17],
            "single-cycle generated configuration rejection persists through the later diagnostic snapshot");
        read_diag('h148,actual_word);
        configure_adc();
        receive_good();
        put(1,'h80,sequence_number);
        at_phase(2511);
        read_diag('h00,actual_word);
        read_diag('h14,actual_word);
        check(!actual_word[13] && &actual_word[2:0],
            "new configuration clears rejection and qualifies a fresh measurement");
        read_diag('h148,actual_word);
        verify_no_power_diagnostics();
        stage="split_axi_revoke";
        for (int stimulus_index=0; stimulus_index<8; stimulus_index++) begin
            split_revoke(stimulus_index[0],stimulus_index[1],stimulus_index[2]);
        end
        $display("AN706_AXIL_SPLIT PASS AW-first/W-first, full/partial STOP and IO disable");
        stage="lock_loss";
        put(1,'h90,1);
        read_fault_frame(4'b1000);
        #2; locked=0;
        #1; check(pwm_stop && adc.frame_fault[3:2]==2'b11,
            "lock loss asserts aggregate immediately; synchronized diagnostics retain two-clock latency");
        repeat(3) @(negedge clk);
        check(adc.frame_fault[3:0]==4'b0100,"lock loss clears split diagnostic validity");
        read_fault_frame(4'b0100);
        locked=1;
        read_fault_frame(4'b1000);
        $display("AN706_LOCK_LOSS PASS aggregate_immediate=1 split_valid_after_two_clocks=1");
        $fclose(stream);
        $display("AN706_RESET PASS inflight_discarded=1 invalid_first_irq=1");
        $display("AN706_DIAGNOSTICS PASS config_reject_snapshot=1 subsequent_config_clears=1");
        $finish;
    end
    initial if (!E3) begin
        #((CAL_ONLY || MBDL4) ? 120000000 : (CONTINUOUS_FRAMES>0 ? (CONTINUOUS_FRAMES+5)*100000 : 20000000));
        $fatal(1,"watchdog stage=%s",stage);
    end
endmodule
