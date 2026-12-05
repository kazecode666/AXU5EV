`timescale 1ns/1ps
// AXI master stands in for the PS. The complete board RTL uses the real ADC model.
module an706_chain_tb;
    localparam [31:0] START_COUNT = 27000;
    localparam signed [63:0] TURN_Q32 = 64'sh6487ed511;
    localparam [31:0] REFERENCE_ID = 32'd4194304, REFERENCE_IQ = -32'd1677722;
    localparam [31:0] OMEGA = 32'd2097152;
    reg clk=0, pwm_clk=0;
    always #10 clk=~clk;
    initial begin #5; forever #5 pwm_clk=~pwm_clk; end
    reg rst_n=0, locked=0, erri_n=1, erru_n=1;
    logic abz_b=0;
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
    reg adc_awvalid=0, adc_wvalid=0, rt_awvalid=0, rt_wvalid=0, rt_arvalid=0;
    wire adc_awready, adc_wready, adc_bvalid, rt_awready, rt_wready, rt_bvalid, rt_arready, rt_rvalid;
    wire [1:0] adc_bresp, rt_bresp, rt_rresp;
    wire [31:0] rt_rdata;

    wire adc_reset, adc_cs, adc_rd, adc_busy, adc_first, ps_revoke;
    wire [15:0] adc_db;
    logic [127:0] stimulus = {16'h8888,16'h7777,16'h6666,16'd15729,16'h7fff,16'hffec,16'hffc4,16'd100};
    logic no_busy = 0;
    ad7606_model converter (
        .convst_i(adc_clock),.reset_i(adc_reset),.cs_n_i(adc_cs),.rd_n_i(adc_rd),
        .words_i(stimulus),.busy_rise_ns_i(32'd41),.conversion_ns_i(32'd4358),.access_ns_i(32'd37),
        .no_busy_i(no_busy),.no_busy_fall_i(1'b0),.force_busy_i(1'b0),
        .bad_first_i(1'b0),.interrupt_read_i(1'b0),.busy_o(adc_busy),.first_o(adc_first),.db_o(adc_db));
    ax03c_an706_observer #(.ADC_POWER_WAIT_CYCLES(50), .CAL_WINDOW_FRAMES(4),
        .SAMPLE_ID_INITIAL(32'hfffffe0c),.ENCODER_INITIAL_COUNT(START_COUNT)) adc (
        .s_axi_aclk(clk), .s_axi_aresetn(rst_n),
        .adc_db_i(adc_db),.adc_busy_i(adc_busy),.adc_first_i(adc_first),.adc_convst_o(adc_clock),
        .adc_reset_o(adc_reset),.adc_cs_n_o(adc_cs),.adc_rd_n_o(adc_rd),.adc_os_o(),
        .abz_a_i(1'b0), .abz_b_i(abz_b), .abz_z_i(1'b0), .pwm_anchor_o(anchor),
        .ax04b_ps_revoke_i(ps_revoke),
        .auto_valid_o(auto_valid), .auto_compare_o(auto_compare), .auto_seq_o(auto_seq), .auto_inhibit_o(auto_inhibit),
        .auto_ready_i(auto_ready), .auto_online_i(auto_online), .auto_applied_seq_i(applied_seq),
        .ax04b_locked_i(locked), .ax04b_erri_n_i(erri_n), .ax04b_erru_n_i(erru_n),
        .ax04b_ctrl_enable_i(ctrl_enable), .ax04b_ref_valid_i(ref_valid), .ax04b_inhibit_i(inhibit),
        .ax04b_reference_i(active_ref), .ax04b_p0_o(p0), .ax04b_frame_o(frame_publish), .ax04b_fault_o(fast_fault),
        .ax04b_invalidate_o(invalidate), .ax04b_p0_id_o(p0_id), .ax04b_frame_data_o(frame),
        .ax04b_pwm_stop_o(pwm_stop), .ax04b_pwm_enable_o(pwm_enable), .ax04b_ctrl_enable_o(ctrl_pin),
        .ax04b_relcon_o(drive_rel), .ax04b_encon_o(drive_en), .ax04b_f_reset_n_o(f_reset_n),
        .s_axi_awaddr(adc_addr), .s_axi_awprot(3'd0), .s_axi_awvalid(adc_awvalid), .s_axi_awready(adc_awready),
        .s_axi_wdata(adc_wdata), .s_axi_wstrb(4'hf), .s_axi_wvalid(adc_wvalid), .s_axi_wready(adc_wready),
        .s_axi_bvalid(adc_bvalid), .s_axi_bready(1'b1), .s_axi_bresp(adc_bresp),
        .s_axi_araddr(diag_addr), .s_axi_arvalid(diag_arvalid), .s_axi_arready(diag_arready),
        .s_axi_rdata(diag_rdata), .s_axi_rvalid(diag_rvalid), .s_axi_rresp(diag_rresp),
        .s_axi_arprot(3'd0), .s_axi_rready(1'b1));

    ax04b_realtime_axi #(.SELFTEST(0), .AN706_PROFILE(1)) realtime_axi (
        .s_axi_aclk(clk), .s_axi_aresetn(rst_n),
        .frame_publish_i(frame_publish), .frame_data_i(frame), .p0_i(p0), .p0_sample_id_i(p0_id),
        .fast_fault_i(fast_fault), .invalidate_i(invalidate), .ps_revoke_o(ps_revoke), .irq_o(irq), .active_reference_o(active_ref),
        .active_valid_o(ref_valid), .inhibit_o(inhibit), .armed_o(armed), .ctrl_enable_o(ctrl_enable),
        .s_axi_awaddr(rt_addr), .s_axi_awprot(3'd0), .s_axi_awvalid(rt_awvalid), .s_axi_awready(rt_awready),
        .s_axi_wdata(rt_wdata), .s_axi_wstrb(4'hf), .s_axi_wvalid(rt_wvalid), .s_axi_wready(rt_wready),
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
    localparam [31:0] GAIN_V = 32'd51200;
    int checks=0, slots=0, phase=0, irq_count=0, good_count=0, bad_count=0;
    int captures=0, adoptions=0, result_count=0, retirements=0, trials=0, stream;
    logic [31:0] sample_id, sequence_number, version=0, quality, actual_word;
    logic [31:0] sampled_count;
    logic [63:0] sample_tick;
    logic previous_applied=0;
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

    function automatic signed [39:0] biased_theta(input logic [31:0] count);
        logic signed [63:0] theta;
        theta=(64'(count)*64'sd943231700270+64'sd524288) >>> 20;
        return 40'(theta+64'sh1_0000_0000-TURN_Q32);
    endfunction

    always @(posedge clk) if (rst_n) begin
        if (p0) begin
            if (slots>0) check(phase==4999 && p0_id-sample_id==32'd500 &&
                adc.tick-sample_tick==64'd5000 && irq_count==slots,"one fixed IRQ per frame, +500/5000 including wrap");
            slots++;
            phase=0;
            sample_id=p0_id;
            sample_tick=adc.tick;
            sampled_count=START_COUNT+32'(abz_b);
            sample_at=$realtime;
            record_event("P0",phase,ref_valid);
        end else phase++;
        if (adc.raw_strobe && adc.raw_valid) begin
            check(phase==272 && adc.raw_id==sample_id && adc.raw_tick==sample_tick,
                "P271 raw bank consumed at P272");
            check(adc.raw_words===converter.sampled,"all eight simultaneous words");
            record_event("RAW_PUBLISHED",phase-1,1);
            record_event("PREPROCESS_IN",phase,1);
        end
        if (adc.result_strobe && adc.raw_valid) begin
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
                check(adc.controller.foc_ia==100*GAIN_I && adc.controller.foc_ib==-60*GAIN_I &&
                      adc.controller.foc_ic==-20*GAIN_I,"three distinct physical current codes, C not reconstructed");
                check(adc.controller.foc_vdc==converter.sampled[79:64]*GAIN_V,
                    "measured same-frame Vdc reaches FOC");
                check(!adc.measured_idc_valid && adc.measured_phase_valid==3'b111,
                    "Idc saturation remains observation-only");
                check(adc.controller.foc_theta == (active_ref[192] ? 40'd0 : biased_theta(sampled_count)),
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
    end

    always @(posedge pwm_clk) begin
        #0.001;
        if (rst_n) begin
            check({j16_high,j16_low,pwm_enable,drive_rel,drive_en,f_reset_n}==10'b0000000001,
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
        check(diag_arready,"diagnostic AXI reader ready");
        diag_addr=address; diag_arvalid=1;
        @(negedge clk);
        diag_arvalid=0;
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
        put(1,'h88,sample_id+500); put(1,'ha0,REFERENCE_ID); put(1,'ha4,REFERENCE_IQ);
        put(1,'ha8,OMEGA); put(1,'hac,0); put(1,'hb0,0); put(1,'hb4,1);
        put(1,'hb8,flags); put(1,'hbc,version);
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

    task automatic verify_no_adopt(input int count_before);
        at_phase(2506);
        check(adoptions==count_before && !armed && !ref_valid,"revoked frame cannot reach the PWM valley");
    endtask

    int before_adopt;
    initial begin
        stream=$fopen("timing.csv","w");
        if (!stream) $fatal(1,"timing evidence file");
        $fdisplay(stream,"scenario,event,slot,sample_id,phase,qualified");
        repeat(5) @(negedge clk);
        rst_n=1; locked=1;
        put(1,'h90,1);
        read_rt('h04,actual_word);
        check(actual_word==3,"AN706 distinct PS profile");
        receive_frame();
        check(!quality[1],"startup frame still publishes IRQ");
        put(1,'h80,sequence_number);
        configure_adc();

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
        $fclose(stream);
        $display("AN706_RESET PASS inflight_discarded=1 invalid_first_irq=1");
        $display("AN706_DIAGNOSTICS PASS config_reject_snapshot=1 subsequent_config_clears=1");
        $finish;
    end
    initial begin
        #20000000;
        $fatal(1,"watchdog stage=%s",stage);
    end
endmodule
