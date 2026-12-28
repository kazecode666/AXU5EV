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
            1,2: begin
                d.stimulus[47:32]=mode==1 ? -16'sd433 : 16'h7fff;
                d.at_phase(275);
                @(posedge d.clk); #0.001;
                d.check(d.pwm_enable && !d.adc.current_trip,"pre-trip P275");
                mark("result");
                fault_id=d.sample_id;
                @(posedge d.clk); #0.001;
                d.check(d.adc.current_trip && power_pins===0 && d.pwm_stop,"P276 fast veto");
                d.receive_frame();
                d.read_rt('h70,data);
                d.check(data==mode,"first trip cause");
                d.read_rt('h74,data);
                d.check(data==fault_id,"first trip frame");
                d.read_rt('h78,data);
                d.check(data==(mode==1 ? 433*d.GAIN_I : 0),"first trip magnitude");
                ack();
                d.stimulus[47:32]=16'hffff;
                d.put(1,'h84,1);
                d.receive_frame();
                d.read_rt('h70,data);
                d.check(data==mode,"STOP and loss of ARM preserve cause");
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
        d.read_rt(0,data); d.check(data==32'h45345004,"PL ID");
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
            d.put(0,12'(12'h114+4*k),d.GAIN_I);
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
            d.put(0,'h114,d.GAIN_I); d.put(0,'h12c,12); d.put(0,'h130,1);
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
            for(int mode=1;mode<=7;mode++) failure(mode);
        end
        $display("AN706_E4 PASS trip_q24=%0d hash=%0d checks=%0d starts=%0d held_drops=%0d",
            `E4_I_TRIP_Q24,`MC_HASH,d.checks,d.starts_seen,relay_drops);
        $fclose(wave); $fclose(d.stream);
        $finish;
    end
endmodule
