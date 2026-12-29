`timescale 1ns/1ps
// AXI master replaces R5. AD7606 model, T10, FOC and PWM. Only the optional
// calibration input replay below differs from control cadence. No state,
// permission or output is forced here. Separate unit covers Q24 boundaries.
module e4_control_tb;
    an706_chain_tb #(.MBDL4(1)) d();
    if (`E4_I_TRIP_Q24 != 0) begin : unit_check
        peak_tb #(.EMBEDDED(1)) exact_limits();
    end
    integer wave, reset_ticks=0, relay_drops=0;
    bit held=0, logging=0;
    logic [31:0] data, fault_id, last_peak=0;
    localparam [31:0] RUN=32'h3a, FIXED=32'h3b, REL=32'h1c, EN=32'h3c;
    localparam [31:0] PWM_OFF=32'h13c, READY=32'h11c, RELEASE=32'h18c;
    wire [8:0] power_pins={d.drive_rel,d.drive_en,d.pwm_enable,d.j16_high,d.j16_low};
    wire [11:0] monitored={d.ctrl_pin,power_pins,d.f_reset_n,d.adc.current_trip};

    always @(negedge d.drive_rel) if (held) begin
        relay_drops++;
        $fatal(1,"RELCON interrupted while held");
    end
    always @(negedge d.clk) if (d.rst_n) begin
        if (!d.f_reset_n) reset_ticks++;
        if (`E4_I_TRIP_Q24==0 && (d.armed || power_pins!==0))
            $fatal(1,"unconfigured outputs");
        if (d.adc.current_sample[27]) last_peak={5'b0,d.adc.phase_peak};
    end

    task automatic mark(input string label);
        $fdisplay(wave,"%0.3f,%s,%s,%0d,%0d,%0d,%0d,%b,%b,%b,%b,%b,%b,%b,%b,%b,%0d",
            $realtime,d.stage,label,d.slots,d.sample_id,d.phase,d.bridge.phase,
            d.ctrl_pin,d.drive_rel,d.drive_en,d.pwm_enable,d.j16_high,d.j16_low,
            d.f_reset_n,d.adc.current_trip,d.adc.current_sample[27],last_peak);
    endtask
    always @(monitored) if (logging) begin #0.001; mark("edge"); end

    task automatic ack;
        d.put(1,'h80,d.sequence_number);
    endtask
    task automatic stop;
        d.put(1,'h84,1);
        d.check(power_pins==0 && !d.armed && d.ctrl_pin && d.f_reset_n,"idle before CTRL_EN falls");
        repeat(10) @(negedge d.clk);
        d.check(!d.ctrl_pin && d.inhibit && power_pins==0,"STOP confirmed");
    endtask

    task automatic start_session;
        d.put(1,'h90,1);
        d.unload=1;
        d.arm_next(0,32'h8c);
        d.read_rt('h70,data);
        d.check(data==0 && d.armed && power_pins==0,"new CLEAR releases latch, ARM alone idle");
    endtask

    // P300 sees the stage applied at P0 and PWM_EN from the previous
    // production interval. Observe the new PWM adoption after P2500 as well.
    task automatic step(input integer expected, input logic [31:0] target);
        d.receive_frame();
        d.read_rt('h58,data);
        d.check(data[6:0]==expected,$sformatf("P300 expected %h got %h",expected,data));
        d.check(d.armed && !d.inhibit && d.ctrl_pin,"continuous permit");
        d.read_rt('hc4,data);
        d.check(data==32'h04007cef,"CH1-3, CH5, calibrated, CTRL_EN, F_Reset, mask, count");
        d.read_rt('h7c,data);
        d.check(data==15729*51202,"same-slot CH5");
        d.read_rt('hc0,data);
        d.check(data==0,"same-slot phase sum");
        mark("adopted");
        d.unload=!target[1] || target[8];
        d.submit(target);
        ack();
        d.at_phase(3030);
        if ((expected & 7)==7)
            d.check(d.pwm_enable && d.applied_seq==d.sample_id,"same-frame PWM updated");
    endtask

    task automatic to_run(input logic [31:0] flags);
        start_session();
        step('h30,REL);
        step('h31,EN);
        step('h33,flags);
        step('h37,flags);
        step('h3f,flags);
    endtask
    task automatic decelerated(input logic [31:0] flags);
        // R5's speed and dwell predicates are covered by the host test.
        // Exercise the final unloaded PWM frame with real ADC code changes.
        d.stimulus[47:0]={16'hffff,16'hfffe,16'd3};
        step('h3f,flags | 'h100);
        step('h3f,PWM_OFF);
        d.check(d.adc.phase_peak==3*d.GAIN_I && !d.adc.controller.foc_id &&
            !d.adc.controller.foc_iq,"unloaded before PWM off");
        step('h33,READY);
        d.check(!d.pwm_enable && d.drive_en && d.drive_rel,"PWM before ENCON");
    endtask

    // END issues the PL STOP while stage 7 is queued or already adopted.
    // Watch the pins continuously, including the first possible PWM edge.
    bit cancelling=0;
    always @(posedge d.pwm_enable or posedge (|{d.j16_high,d.j16_low}))
        if (cancelling) $fatal(1,"unexpected first PWM during END");
    task automatic cancel_start(input logic [31:0] flags, input bit adopted);
        d.stage=$sformatf("end_%s_%s",flags==FIXED ? "align" : "start",
                         adopted ? "active" : "queued");
        start_session();
        step('h30,REL);
        step('h31,EN);
        cancelling=1;
        step('h33,flags);
        if (adopted) begin
            d.receive_frame();
            d.read_rt('h58,data);
            d.check(data[6:0]=='h37 && !d.pwm_enable,"adopted before first PWM");
            if (flags==RUN) d.at_phase(661); // late cancellation, just before P669
        end else d.check(!d.pwm_enable && d.drive_en && d.drive_rel,"queued, enable only");
        mark("end");
        fork
            begin
                stop();
                if (!adopted) d.receive_frame();
                ack();
            end
            begin
                // The CTRL_EN release tail can extend beyond this edge.
                d.at_phase(669);
                @(posedge d.clk); #0.001;
                mark("p669");
            end
        join
        d.at_phase(2501);
        @(posedge d.clk); #0.001;
        mark("p2501");
        d.check(!d.starts_seen && power_pins===0 && d.inhibit && !d.armed,
                "no first output or restart after END");
        cancelling=0;
    endtask

    task automatic failure(input integer mode);
        d.stage=$sformatf("fault_%0d",mode);
        to_run(RUN);
        case(mode)
            1,2,8: begin
                d.stimulus[47:32]=mode==1 ? -16'sd433 : mode==8 ? 16'sd433 : 16'h7fff;
                d.at_phase(275);
                @(posedge d.clk); #0.001;
                d.check(d.pwm_enable && !d.adc.current_trip,"pre-trip P275");
                mark("result");
                fault_id=d.sample_id;
                @(posedge d.clk); #0.001;
                d.check(d.adc.current_trip && power_pins===0 && d.pwm_stop,"P276 fast veto");
                d.receive_frame();
                d.read_rt('h70,data);
                d.check(data==(mode==8 ? 1 : mode),"first trip cause");
                d.read_rt('h74,data);
                d.check(data==fault_id,"first trip frame");
                d.read_rt('h78,data);
                d.check(data==(mode==2 ? 0 : 433*d.GAIN_I),"first trip magnitude");
                d.read_rt('hdc,data);
                if (mode==2) d.check(data[1:0]==0,"no phase invented for invalid sample");
                else begin
                    d.check(data==32'h1f03,"valid trip phase C, raw, Udc and phases");
                    d.read_rt('he0,data);
                    d.check($signed(data)==(mode==1 ? 433 : -433)*d.GAIN_I,"first signed trip");
                    $display("E4_TRIP sample=%0d phase=C iq24=%0d limit=%0d",fault_id,$signed(data),`E4_I_TRIP_Q24);
                    d.read_rt('hf4,data);
                    d.check($signed(data[15:0])==(mode==1 ? -433 : 433),"first raw C");
                    d.read_rt('hfc,data); d.check(data==15729*51202,"first trip CH5");
                end
                ack();
                d.stimulus[47:32]=16'hffff;
                d.put(1,'h84,1);
                d.receive_frame();
                d.read_rt('h70,data);
                d.check(data==(mode==8 ? 1 : mode),"STOP and loss of ARM preserve cause");
                if (mode!=2) begin
                    d.read_rt('hec,data);
                    d.check($signed(data)==(mode==1 ? 433 : -433)*d.GAIN_I,"latched first C after STOP");
                end
                ack();
            end
            3: begin
                step('h3f,PWM_OFF);
                d.at_phase(100);
                d.check(d.drive_en && !d.pwm_enable,"downgrade before STOP");
                stop();
            end
            4,5: begin
                if(mode==4) d.erri_n=0; else d.erru_n=0;
                #3; d.check(power_pins===0,"asynchronous independent interlock");
                d.erri_n=1; d.erru_n=1;
            end
            6: begin
                step('h3f,EN);
                d.at_phase(100);
                d.check(!d.armed && d.inhibit,"untagged reverse rejected");
            end
            7: begin
                step('h3f,PWM_OFF);
                step('h33,READY);
                d.receive_frame();
                d.check(d.drive_rel && !d.drive_en && !d.pwm_enable,"READY before missed P0");
                ack();
                d.at_phase(50);
                d.check(!d.armed && d.inhibit,"missing committed reference drops hold");
            end
        endcase
        repeat(14) @(negedge d.clk);
        d.check(power_pins===0 && !d.armed && !d.ctrl_pin && d.inhibit,"no spontaneous restart");
    endtask

    // Use the same two AXI writes as R5 after the explicit manual action.
    // Mode, watchdog, output gating and readback are deployment RTL.
    always @(posedge d.pwm_clk) if (d.realtime_axi.ch5_mode)
        d.check({d.armed,d.drive_en,d.pwm_enable,d.j16_high,d.j16_low}===0 &&
                d.pwm_stop && d.inhibit,"independent mode cannot drive bridge");

    task automatic check_relay(input logic [3:0] bits);
        d.read_rt('hd0,data);
        $display("CH5_RT sample=%0d mode/request/permit/out=%b%b%b%b pins=%b",d.sample_id,
            data[0],data[1],data[2],data[3],power_pins);
        d.check(data==bits && power_pins=={bits[3],8'd0},"independent relay readback");
        d.read_rt('h58,data);
        d.check(data[4:0]==bits[3],"logical drive status");
    endtask

    task automatic independent_on;
        d.put(1,'hd0,1);
        check_relay(1);
        d.put(1,'hd8,1);
        d.put(1,'hd0,3);
        check_relay(15);
    endtask

    task automatic relay_session;
        d.stage="independent";
        d.put(1,'hd8,1); // cannot pre-grant before entry
        check_relay(0);
        d.put(1,'hd0,1);
        d.put(1,'hd0,3);
        check_relay(1);
        d.put(1,'hd8,1);
        check_relay(5);
        d.put(1,'hd0,3);
        check_relay(15);
        d.put(1,'h84,2); d.put(1,'h84,4);
        d.submit(FIXED,0,6);
        check_relay(15);
        ack();
        d.stimulus[79:64]=7864;
        d.receive_frame();
        check_relay(15);
        d.put(1,'hd0,0);
        check_relay(0);
        d.check(d.adc.cal_count==1024 && d.adc.cal_done_seen,"normal exit retained offsets");
        independent_on();
        d.put(1,'hd8,0);
        check_relay(1);
        d.put(1,'hd8,1);
        check_relay(5);
        d.put(1,'hd0,3);
        check_relay(15);
        stop();
        check_relay(0);
        ack();
        d.put(1,'h90,1);
        repeat(3) begin d.receive_frame(); ack(); end
        check_relay(0);
        independent_on();
        d.erri_n=0;
        repeat(6) @(negedge d.clk);
        check_relay(0);
        d.erri_n=1;
        repeat(3) begin d.receive_frame(); ack(); end
        check_relay(0);
        independent_on();
        d.receive_frame();
        // Leave this event pending to model a stalled CPU.
        repeat(5001) @(negedge d.clk);
        check_relay(0);
        ack();
        d.put(1,'hd8,0);
        d.stimulus[79:64]=0;
        d.receive_frame();
        check_relay(0);
        $display("CH5_RELAY PASS manual=1 no_bus=1 release=1 permit_loss=1 STOP=1 ERRI=1 overrun=1");
    endtask

    // Exercise the signed fractional product of each sealed T10 lane.
    // Equal inputs here check rounding, separate ADC words in test_modes
    // check the board routing and phase identity.
    logic signed [15:0] raw;
    logic signed [31:0] bias;
    wire signed [63:0] rounded [0:2];
    wire [2:0] valid;
    AX03C_AN706_CH1_Ia lane_a(d.clk,!d.rst_n,1'b1,raw,bias,-32'sd58182,
        1'b1,1'b1,1'b1,1'b1,1'b1,rounded[0],valid[0]);
    AX03C_AN706_CH2_Ib lane_b(d.clk,!d.rst_n,1'b1,raw,bias,-32'sd58182,
        1'b1,1'b1,1'b1,1'b1,1'b1,rounded[1],valid[1]);
    AX03C_AN706_CH3_Ic lane_c(d.clk,!d.rst_n,1'b1,raw,bias,-32'sd58182,
        1'b1,1'b1,1'b1,1'b1,1'b1,rounded[2],valid[2]);
    task automatic round_check(input integer code, offset, expected);
        raw=code; bias=offset;
        repeat (3) @(negedge d.clk);
        for (int k=0;k<3;k++)
            d.check(valid[k] && rounded[k]==expected,"signed T10 nearest/even");
    endtask
    initial begin
        wait(d.rst_n);
        @(negedge d.clk);
        for (int sign=-1;sign<=1;sign+=2) begin
            round_check(sign*12, sign*12*65536, 0);
            round_check(sign*12, sign*(12*65536+16384), sign*14546);
            round_check(sign*12, sign*(12*65536+49152), sign*43636);
            round_check(-sign*120, sign*65536, sign*121*58182);
        end
        $display("E4_ROUND PASS channels=3 signed_gain=-58182 q16_bias=1 ties_even=1");
    end

    wire history_pass;
    e4_history_tb history_check(.passed(history_pass));
    localparam [31:0] VOLTAGE=32'h63f, CURRENT_FIXED=32'h43b;
    localparam [63:0] QUARTER=64'd6746518852;
    localparam signed [31:0] HALF=32'sd8388608;
    // Independent elaboration of the sealed DUT with the same frozen inputs.
    // Check the wiring and all port conversions against its exact outputs.
    wire [31:0] ref_u, ref_v, ref_w;
    wire [63:0] ref_id, ref_iq, ref_ud, ref_uq, ref_raw_d, ref_raw_q;
    AX04_FOC_FOC_DUT original(
        .clk(d.clk), .reset(d.adc.controller.core_reset), .reset_FOC_DUT_tc(1'b0),
        .clk_enable(1'b1), .ia(d.adc.controller.foc.ia_h), .ib(d.adc.controller.foc.ib_h),
        .ic(d.adc.controller.foc.ic_h), .theta_e(d.adc.controller.foc.theta_h),
        .omega_e(d.adc.controller.foc.omega_h), .iq_ref(d.adc.controller.foc.iq_h),
        .id_ref(d.adc.controller.foc.id_h), .PI_Reset_EN(d.adc.controller.foc.pi_h),
        .Vdc(d.adc.controller.foc.vdc_h), .ce_out(),
        .duty_u_cmd(ref_u), .duty_v_cmd(ref_v), .duty_w_cmd(ref_w),
        .obs_id(ref_id), .obs_iq(ref_iq), .obs_ud(ref_ud), .obs_uq(ref_uq),
        .obs_ud_raw(ref_raw_d), .obs_uq_raw(ref_raw_q));
    integer matched=0;
    always @(posedge d.clk) if (d.adc.controller.foc.phase==314 &&
            d.adc.controller.capture_valid && !d.adc.controller.foc.voltage_h) begin
        d.check({ref_u,ref_v,ref_w,ref_id,ref_iq,ref_ud,ref_uq,ref_raw_d,ref_raw_q} ===
            {d.adc.controller.foc.du,d.adc.controller.foc.dv,d.adc.controller.foc.dw,
             d.adc.controller.foc.obs_id,d.adc.controller.foc.obs_iq,
             d.adc.controller.foc.obs_ud,d.adc.controller.foc.obs_uq,
             d.adc.controller.foc.obs_ud_raw,d.adc.controller.foc.obs_uq_raw},
             "closed-loop T06 exact duty and all dq ports");
        matched++;
    end

    // At P300, submit the requested k+1 reference and retire the IRQ.
    task automatic issue(input logic [31:0] flags, input integer rd, rq,
                         input logic [63:0] theta, input int result=1);
        d.version++;
        d.put(1,'h88,d.sample_id+500);
        d.put(1,'ha0,rd); d.put(1,'ha4,rq);
        d.put(1,'ha8,0); d.put(1,'hac,0);
        d.put(1,'hb0,theta[31:0]); d.put(1,'hb4,theta[63:32]);
        d.put(1,'hb8,flags); d.put(1,'hbc,d.version);
        d.put(1,'h8c,32'h434f4d4d);
        d.read_rt('h28,data);
        d.check(data==result,"test reference receipt");
        ack();
    endtask

    task automatic check_history(input logic [31:0] id, input logic [63:0] tick,
                      input logic [31:0] expected_seq);
        d.read_diag(12'h800 | (id & 12'h7fc),data);
        d.check(data==expected_seq,"requested history sequence");
        d.read_diag('h08,data); d.check(data[0],"history valid");
        d.read_diag('h18,data); d.check(data==id,"requested sample");
        d.read_diag('h1c,data); d.check(data==tick[31:0],"requested tick low");
        d.read_diag('h20,data); d.check(data==tick[63:32],"requested tick high");
    endtask

    function automatic real magnitude(input real x);
        return x<0 ? -x : x;
    endfunction

    task automatic check_open(input integer rd, rq, input logic [63:0] theta,
                              input integer expected_vdc);
        real alpha, beta, uv, vw;
        logic [31:0] du,dv,dw;
        d.at_phase(3030);
        d.check(d.pwm_enable && d.applied_seq==d.sample_id &&
            d.adc.controller.foc_pi && d.adc.controller.foc_voltage,"open-loop adoption with PI clear");
        d.check(d.adc.controller.foc_vdc==expected_vdc,"measured same-slot bus");
        d.check(d.adc.raw_dq=={32'(rq>>>4),32'(rd>>>4)} &&
                d.adc.dq_observation[127:64]==d.adc.raw_dq,"ud/uq raw and limited at Q20");
        d.check(d.adc.controller.foc_theta==theta,"test angle reaches the transforms");
        du=d.adc.controller.duty_u; dv=d.adc.controller.duty_v; dw=d.adc.controller.duty_w;
        alpha=(theta==0 ? rd : -rq)/16777216.0;
        beta=(theta==0 ? rq : rd)/16777216.0;
        // Line differences cancel the SVPWM common mode. Use the ADC-derived
        // Udc at this sample, not the nominal value or an estimated voltage.
        uv=($itor(du)-$itor(dv))*(expected_vdc/16777216.0)/1073741824.0;
        vw=($itor(dv)-$itor(dw))*(expected_vdc/16777216.0)/1073741824.0;
        $display("E4_VOLTAGE sample=%0d theta_q32=%0d ud=%0d uq=%0d bus=%0d duty=%0d,%0d,%0d uv=%f vw=%f",
            d.sample_id,theta,rd,rq,expected_vdc,du,dv,dw,uv,vw);
        d.check(magnitude(uv-(1.5*alpha-0.86602540378*beta))<0.0001 &&
                magnitude(vw-1.73205080757*beta)<0.0001,"inverse Park + SVPWM line voltage");
    endtask

    task automatic test_modes;
        logic [31:0] id, seq_id;
        logic [63:0] tick;
        logic [95:0] duties;
        logic [31:0] last_version;
        d.stage="polarity";
        d.put(1,'h90,1);
        d.stimulus[47:0]=0;
        d.receive_good(); ack();
        for (int lane=0;lane<3;lane++) begin
            for (int sign=-1;sign<=1;sign++) begin
                d.stimulus[47:0]=0;
                d.stimulus[16*lane+:16]=sign*64;
                d.receive_frame();
                d.read_rt('hc0,data);
                d.check($signed(data)==-sign*64*d.GAIN_I,"negative gain at IRQ, i_sum observation");
                ack();
                d.at_phase(2511);
                d.read_diag(0,data);
                for (int k=0;k<3;k++) begin
                    d.read_diag('h34+4*k,data);
                    d.check($signed(data)==(k==lane ? -sign*64*d.GAIN_I : 0),
                        "signed Q24 amplitude, order and unexcited lanes");
                end
                d.read_diag('h150,data);
            end
        end
        $display("E4_POLARITY PASS CH1/A CH2/B CH3/C G24=-58182 zero_and_plus_minus_64");
        d.stimulus[47:0]=0;
        d.stage="fixed_current";
        start_session();
        step('h30,REL);
        step('h31,EN);
        d.receive_frame(); issue(CURRENT_FIXED,HALF,-20132659,0);
        d.receive_frame(); issue(CURRENT_FIXED,-HALF,20132659,0);
        d.at_phase(3030);
        d.check(d.pwm_enable && !d.adc.controller.foc_pi &&
            $signed(d.adc.raw_dq[31:0])>0 && $signed(d.adc.raw_dq[63:32])<0 &&
            d.adc.raw_dq!=d.adc.dq_observation[127:64],"fixed current PI and limiter");
        $display("E4_CURRENT raw=%0d,%0d limited=%0d,%0d",
            $signed(d.adc.raw_dq[31:0]),$signed(d.adc.raw_dq[63:32]),
            $signed(d.adc.dq_observation[95:64]),$signed(d.adc.dq_observation[127:96]));
        d.receive_frame(); issue(CURRENT_FIXED,0,0,QUARTER);
        d.at_phase(3030);
        d.check($signed(d.adc.raw_dq[31:0])<0 && $signed(d.adc.raw_dq[63:32])>0,"reversed PI response");
        d.receive_frame(); issue(PWM_OFF,0,0,0);
        d.at_phase(3030);
        d.check(d.pwm_enable && d.adc.controller.foc_id==0 && d.adc.controller.foc_iq==0 &&
            d.adc.controller.foc_theta==QUARTER,"zero current references at nonzero fixed angle");
        step('h33,READY);
        step('h31,RELEASE);
        d.receive_frame(); ack(); stop();

        // Apply only the existing P3 values. Explicitly check the conversion,
        // active bias and still valid three-phase calibration.
        d.put(1,'h90,1);
        d.receive_good(); ack();
        d.put(0,'h124,57638); d.put(0,'h110,16013616);
        d.put(0,'h12c,25); d.put(0,'h130,16);
        d.stimulus[79:64]=14512;
        d.receive_good(); d.read_rt('hd4,data);
        d.check(data==57638 && d.adc.bus_bias==16013616,"P3 coefficients retained");
        d.read_rt('h7c,data);
        d.check(data==822358904 && d.adc.cal_count==1024,"P3 effective Q24 and calibration");
        for (int i=0;i<3;i++)
            d.check(d.adc.active_version[i]==19 && d.adc.active_bias[i]==0,"P3 leaves phase bias intact");
        $display("E4_CH5 PASS G24=57638 B16=16013616 raw=14512 Udc_Q24=%0d",data);
        ack();
        d.stage="voltage";
        start_session();
        d.receive_frame(); issue(REL,0,0,0);
        d.receive_frame(); issue(EN,0,0,0);
        d.receive_frame(); issue(VOLTAGE,HALF,0,0);
        d.receive_frame();
        id=d.sample_id; tick=d.sample_tick; last_version=d.version;
        issue(VOLTAGE,HALF,0,0);
        check_open(HALF,0,0,822358904);
        duties={d.adc.controller.duty_u,d.adc.controller.duty_v,d.adc.controller.duty_w};
        d.read_diag(0,seq_id);
        d.stimulus[47:0]={16'hffec,16'hffc4,16'd200};
        d.receive_frame(); issue(VOLTAGE,-HALF,0,0);
        d.read_rt('h58,data);
        d.check(data[3:0]==15,"i_sum > 100 mA does not gate PWM");
        check_open(HALF,0,0,822358904);
        d.check(duties=={d.adc.controller.duty_u,d.adc.controller.duty_v,d.adc.controller.duty_w} &&
            d.adc.dq_observation[63:0]!=0,"changing currents do not modulate voltage");
        d.receive_frame(); issue(VOLTAGE,0,HALF,0);
        check_open(-HALF,0,0,822358904);
        d.receive_frame(); issue(VOLTAGE,0,-HALF,0);
        check_open(0,HALF,0,822358904);
        d.receive_frame(); issue(VOLTAGE,HALF,0,QUARTER);
        check_open(0,-HALF,0,822358904);
        d.stimulus[79:64]=10898;
        d.receive_frame(); issue(VOLTAGE,0,0,QUARTER);
        check_open(HALF,0,QUARTER,614055172);
        d.receive_frame(); issue(PWM_OFF,0,0,0);
        check_open(0,0,QUARTER,614055172);
        d.receive_frame(); issue(READY,0,0,0);
        d.receive_frame(); issue(RELEASE,0,0,0);
        d.receive_frame(); ack(); stop();
        check_history(id,tick,seq_id);
        d.read_diag('hb0,data);
        d.check(data[8] && data[1] && !data[4],"history has valid voltage reference");
        d.read_diag('hc0,data); d.check(data==last_version,"history adopted version");
        d.read_diag('hd0,data); d.check(data==HALF,"history ud_ref");
        d.read_diag('h10c,data); d.check(data==id,"history PWM receipt");
        d.read_diag('h150,data);
        $display("E4_VOLTAGE PASS signed_axes=4 fixed_angle=2 feedback_independent=1 history_after_stop=1");
        d.stimulus[47:0]=0;
        for (int invalid=0;invalid<4;invalid++) begin
            start_session();
            d.receive_frame();
            case (invalid)
                0: issue(VOLTAGE,HALF+1,0,0,4);
                1: issue(VOLTAGE,0,-HALF-1,0,4);
                2: issue(VOLTAGE & ~32'd4,0,0,0,4);
                3: issue(VOLTAGE & ~32'd1024,0,0,0,4);
            endcase
            d.check(!d.armed && d.inhibit && power_pins===0,"invalid voltage packet revokes");
        end
        $display("E4_REJECT PASS voltage_positive=1 voltage_negative=1 no_reset=1 no_test_angle=1");
    endtask

    initial begin
        d.stream=$fopen("timing.csv","w");
        wave=$fopen("e4_wave.csv","w");
        d.check(wave && d.stream,"open output files");
        $fdisplay(wave,"ns,scenario,event,frame,sample_id,pl_phase,pwm_phase,CTRL_EN,RELCON,ENCON,PWM_EN,high_210,low_210,F_Reset_n,trip,current_valid,last_peak_q24");
        repeat(6) @(negedge d.clk);
        d.rst_n=1; d.locked=1;
        d.stimulus[79:64]=0;
        d.stimulus[47:0]=0;
        d.erri_n=0;
        logging=1;
        d.read_rt(0,data); d.check(data==32'h45345006,"PL ID");
        d.read_rt('hcc,data); d.check(data==d.GAIN_V,"PL CH5 gain");
        d.read_rt('hc8,data); d.check(data[2]==0,"initial config tag");
        d.read_rt('h6c,data); d.check(data==`E4_I_TRIP_Q24,"PL trip");
        d.read_rt('h60,data); d.check(data==`MC_HASH,"PL hash");
        d.receive_frame(); ack();
        d.put(1,'h90,1);
        repeat(2) begin d.receive_frame(); ack(); end
        d.put(0,'h134,32'h46525354);
        d.check(!d.f_reset_n,"bounded reset");
        wait(d.f_reset_n);
        d.check(reset_ticks==5000,"reset length");
        d.receive_frame(); ack();
        d.put(0,'h134,32'h46525354);
        d.check(d.f_reset_n,"no retrigger");
        stop();
        d.put(1,'h90,1);
        repeat(2) begin d.receive_frame(); ack(); end
        d.put(0,'h134,32'h46525354);
        d.check(!d.f_reset_n,"manual reset next session");
        stop();
        d.erri_n=1;
        d.put(1,'h90,1);
        for (int k=0;k<4;k++) begin
            d.put(0,12'(12'h100+4*k),32'd65536);
            d.put(0,12'(12'h114+4*k),k<3 ? -d.GAIN_I : d.GAIN_I);
        end
        d.put(0,'h128,15); d.put(0,'h12c,7); d.put(0,'h130,1);
        d.put(1,'h5c,7500);
        d.receive_frame(); ack();
        if ($test$plusargs("E4_ZERO_REPLAY")) begin
            force d.adc.ax04b_calibration_blocked_i=1;
            d.put(0,'h130,2);
            repeat(4) @(negedge d.clk);
            release d.adc.ax04b_calibration_blocked_i;
            d.receive_frame(); d.read_rt('hc4,data); ack();
            d.check(data[8] && d.adc.cal_start_denied && !data[4],"START denied");
            d.put(0,'h130,8);
            d.receive_frame(); d.read_rt('hc4,data); ack();
            d.check(!data[8] && !d.adc.cal_start_denied,"clear previous START denial");
            d.put(0,'h12c,8); d.put(0,'h130,1);
            d.receive_frame(); ack();
            d.put(0,'h12c,9); d.put(0,'h130,2);
            wait(d.adc.cal_busy);
            // Advance only the slot counter. The terminal P0, abort and PL
            // result latches run unmodified. R5 tests use the full interval.
            force d.adc.cal_slots=2047;
            wait(d.adc.cal_timed_out);
            release d.adc.cal_slots;
            d.receive_frame(); d.read_rt('hc4,data);
            d.check(data[8] && !data[4] && !d.armed,"timeout and revoke");
            d.read_rt('hc8,data);
            d.check(data[2:1]==0,"two full applies so far");
            d.put(0,'h12c,10); d.put(0,'h130,1);
            d.read_rt('hc8,data);
            d.check(data[2:1]==2,"old frozen IRQ, new live tag");
            d.read_rt('hc4,data);
            d.check(data[8],"previous timeout still in old pending IRQ");
            ack();
            d.receive_frame(); d.read_rt('hc4,data); ack();
            d.check(!data[9] && !data[8] && !d.adc.cal_timed_out,"new configuration retires timeout");
            d.put(0,'h114,0); d.put(0,'h12c,11); d.put(0,'h130,1);
            d.receive_frame(); d.read_rt('hc4,data); ack();
            d.check(data[9] && !data[8],"reject new zero phase gain");
            d.at_phase(2511);
            d.read_diag('h00,data); d.read_diag('h14,data);
            d.check(data[13] && !data[16:14],"diagnostic reports only new rejection");
            d.read_diag('h148,data);
            d.put(0,'h114,-d.GAIN_I); d.put(0,'h12c,12); d.put(0,'h130,1);
            d.receive_frame(); d.read_rt('hc4,data); ack();
            d.check(!data[9] && !data[8],"new valid APPLY retires rejection");
            $display("E4_CAL_RECOVERY PASS denied->clear timeout(P0@2047)->apply frozen_tag=0 live_tag=1 rejected_gain=0 diag=bit13");
        end
        d.put(0,'h12c,19); d.put(0,'h130,2);
        d.stage="calibration";
        if ($test$plusargs("E4_ZERO_REPLAY")) begin
            // Replay one captured, valid zero conversion into the generated
            // offset accumulator. All 1024 contributions and the real commit
            // are required. Only while disarmed, after P300, before next P0.
            d.receive_frame(); ack();
            d.check(d.adc.cal_count==1 && !d.armed && d.pwm_stop && d.adc.raw_valid &&
                d.adc.raw_words[47:0]==0,"initial synchronized zero sample");
            d.cal_replay=1;
            force d.adc.preprocess.u_Calibrate_Offsets.sample_strobe=1;
            repeat(1023) @(negedge d.clk);
            release d.adc.preprocess.u_Calibrate_Offsets.sample_strobe;
            repeat(5) @(negedge d.clk);
            d.cal_replay=0;
            d.check(d.adc.cal_count==1024 && d.adc.cal_done_seen && d.pwm_stop && !d.armed,
                "calibration accumulated and committed before next slot");
            $display("E4_ZERO_REPLAY PASS synchronized=1 replayed=1023");
        end else repeat(1024) begin
            d.receive_frame();
            d.check(!d.quality[1] && d.pwm_stop,"zero calibration inhibited");
            ack();
        end
        d.receive_frame();
        d.read_rt('hc4,data);
        d.check(data==32'h04003ce7 && !d.quality[1],"calibrated without CH5");
        if (`E4_I_TRIP_Q24!=0) relay_session();
        ack();
        d.put(0,'h124,0);
        d.put(0,'h128,31); d.put(0,'h12c,20); d.put(0,'h130,16);
        d.receive_frame(); d.read_rt('hc4,data); ack();
        d.check(data[9] && !d.adc.active_enable[4] && !d.adc.bus_version,"reject zero CH5 gain");
        d.put(0,'h124,51202);
        for (int seq=20;seq<=22;seq++) begin
            d.put(0,'h110,seq==20 ? 65536 : 0);
            d.put(0,'h128,seq==21 ? 15 : 31);
            d.put(0,'h12c,seq); d.put(0,'h130,16);
            d.receive_frame();
            d.read_rt('hc4,data);
            d.check(d.adc.cal_count==1024 && d.adc.cal_done_seen && !d.adc.cal_busy &&
                d.adc.active_enable==(seq==21 ? 15 : 31) && d.adc.active_version[4]==seq &&
                d.adc.measured_versions[159:128]==seq && d.adc.active_bias[4]==(seq==20 ? 65536 : 0),
                "independent bus adoption");
            for (int i=0;i<3;i++)
                d.check(d.adc.active_version[i]==19 && d.adc.measured_versions[32*i+:32]==19 &&
                    d.adc.active_bias[i]==0,"CH5 preserved actual calibrated offset, not seed");
            $display("BUS seq=%0d mask=%0d phases=19/19 bias=0 count=1024",seq,d.adc.active_enable);
            d.read_rt('hd4,data);
            d.check(data==(seq==21 ? 0 : 51202),"effective gain after apply/withdraw");
            d.read_rt('hc4,data);
            if (seq!=22) ack();
        end
        d.check(data==32'h04007cef && !d.quality[1],"calibrated with 0 V, no FOC");
        d.read_rt('h7c,data);
        d.check(data==0,"valid zero volts");
        mark("zero_done");
        ack();
        if ($test$plusargs("E4_ZERO_REPLAY")) begin
            d.put(0,'h124,51189);
            d.put(0,'h110,32'h00648000);
            d.put(0,'h12c,23); d.put(0,'h130,16);
            for (int i=0; i<4; i++) begin
                d.stimulus[79:64]=i==3 ? 16'h8000 : 101-i;
                d.receive_frame(); d.read_rt('hc4,data);
                d.check(data[3]==(i==0) && !d.armed && power_pins===0,"crossing quality");
                d.read_rt('hc8,data);
                d.check(data[0]==(i==1),"only minus half a code");
                $display("CH5 raw=%0d bias=100.5 valid=%b residual=%b", $signed(d.adc.measured_raw[79:64]),
                    d.adc.measured_vdc_valid,data[0]);
                ack();
            end
            d.stimulus[79:64]=15729;
            d.receive_frame();
            d.read_rt('hd4,data); d.check(data==51189,"lower active gain");
            // 15628.5 * 51189 = 800007286.5, ties to even in T10.
            d.read_rt('h7c,data);
            d.check(data==800007286,$sformatf("lower gain and fractional bias got %0d",data));
            $display("CH5 G24=51189 B16=6586368 raw=15729 Udc_Q24=%0d",data);
            ack();
            d.put(0,'h124,51202);
            d.put(0,'h110,0);
            d.put(0,'h12c,24); d.put(0,'h130,16);
        end
        d.stimulus[79:64]=16'd15729;
        d.receive_frame();
        d.read_rt('hd4,data); d.check(data==51202,"higher active gain");
        d.read_rt('h7c,data); d.check(data==15729*51202,"higher gain Udc");
        $display("CH5 G24=51202 B16=0 raw=15729 Udc_Q24=%0d",data);
        ack();
        d.stimulus[47:0]={16'hffce,16'hffce,16'd100};
        if (`E4_I_TRIP_Q24==0) begin
            d.receive_good();
            d.put(1,'h84,2); d.put(1,'h84,4);
            d.check(!d.armed && d.inhibit && power_pins===0,"CLEAR and ARM blocked");
            d.submit(REL,0,6);
            ack();
            stop();
        end else if ($test$plusargs("E4_CANCEL")) begin
            cancel_start(FIXED,0);
            cancel_start(FIXED,1);
            cancel_start(RUN,0);
            cancel_start(RUN,1);
            d.stage="deadline";
            d.put(1,'h90,1);
            d.unload=1;
            d.arm_next(4984,32'h8c);
            d.receive_frame();
            d.submit(REL,4985,2);
            ack();
            d.receive_frame();
            d.check(!d.drive_rel && !d.drive_en && !d.pwm_enable && power_pins===0,
                    "late stage 1 cannot be adopted");
            ack();
            // Missing the next P0 reference already revoked CTRL_EN.
            d.check(!d.ctrl_pin && d.inhibit && !d.armed && d.f_reset_n,
                    "missed reference revokes power and shared buffer");
            $display("E4_DEADLINE PASS accepted=4984 rejected=4985");
            $display("E4_CANCEL PASS queued=2 adopted=2 starts=%0d",d.starts_seen);
        end else begin
            d.stage="align";
            to_run(FIXED);
            held=1;
            decelerated(FIXED);
            d.stage="ready";
            step('h31,READY);
            step('h31,EN);
            d.stage="speed";
            step('h33,RUN);
            step('h37,RUN);
            decelerated(RUN);
            d.stage="pause";
            step('h31,READY);
            step('h31,EN);
            d.stage="position";
            step('h33,RUN);
            step('h37,RUN);
            d.stage="finish";
            decelerated(RUN);
            step('h31,RELEASE);
            held=0;
            d.receive_frame();
            d.read_rt('h58,data);
            d.check(data[6:0]=='h20 && d.armed && power_pins===0 && d.ctrl_pin,"relay released");
            mark("adopted");
            ack();
            stop();
            d.check(d.starts_seen==3 && {d.seen_h,d.seen_l,d.checked_h,d.checked_l}==12'hfff,
                "six pins, first valley and dead time, three starts");
            for(int mode=1;mode<=8;mode++) failure(mode);
            test_modes();
            d.check(matched>=10,"T06 sampled comparison executed");
            $display("E4_CLOSED_EQUIVALENCE PASS full_width_dq_duties=%0d",matched);
        end
        d.check(history_pass,"full history stress complete");
        $display("AN706_E4 PASS trip_q24=%0d hash=%0d checks=%0d starts=%0d held_drops=%0d",
            `E4_I_TRIP_Q24,`MC_HASH,d.checks,d.starts_seen,relay_drops);
        $fclose(wave); $fclose(d.stream);
        $finish;
    end
endmodule
