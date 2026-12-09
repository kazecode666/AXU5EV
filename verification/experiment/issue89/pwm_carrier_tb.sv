`timescale 1ns/1ps
// 直接连生产 PWM 模块。以时钟编号和预定事务推导输出，不使用 DUT 比较器或等待计数器作参考。
module pwm_carrier_tb #(parameter int MUTATION=0);
    localparam int PERIOD=10000, HALF=5000, DEAD=100, LAST_TICK=91234;
    localparam logic [38:0] MID={13'd3500,13'd2500,13'd500};
    localparam logic [38:0] STEP={13'd2200,13'd900,13'd4600};
    localparam logic [38:0] EXTREMES={13'd49,13'd5000,13'd0};
    localparam logic [38:0] NARROW={13'd4951,13'd4949,13'd51};
    localparam logic [38:0] EXACT={13'd50,13'd0,13'd5000};
    localparam logic [38:0] ENDPOINT={13'd4949,13'd51,13'd4950};

    logic clk=0, resetn=0, anchor=0, inhibit=0, request=0;
    logic [6:0] permission=0;
    logic [38:0] compare=0;
    logic [31:0] seq=0;
    wire accepted, applied, pending, started, valley, peak;
    wire [31:0] active_seq;
    wire [38:0] active_compare;
    wire [13:0] phase;
    wire [2:0] high, low, requested;
    // 反例 1 仅打断测试观测的 W 相两路；反例 2 仅缩短仿真实例的低侧死区。
    wire [5:0] observed = {high,low} & (MUTATION==1 ? 6'b011011 : 6'b111111);
    always #5 clk=~clk;
    pwm_three_phase #(.DEAD_LOW(MUTATION==2 ? 99 : pwm_parameters::DEAD_LOW)) dut(
        .clk(clk),.resetn(resetn),.fast_inhibit(inhibit),.anchor(anchor),
        .request(request),.request_compare(compare),.request_seq(seq),.permission(permission),
        .accepted(accepted),.applied(applied),.active_seq(active_seq),.active_compare(active_compare),
        .pending(pending),.started(started),.phase(phase),.valley(valley),.peak(peak),
        .high_o(high),.low_o(low),.high_request(requested));

    initial begin
        int log_file, expected_seq=0, queued_seq=0;
        int desired_since[6];
        logic [38:0] expected_compare=0, queued_compare=0;
        bit ref_enabled=0, queued=0;
        logic [5:0] previous_want=0;

        log_file=$fopen("pwm_samples.csv","w");
        if(!log_file)$fatal(1,"cannot preserve PWM evidence");
        $fdisplay(log_file,"tick,phase,seq,permit,high,low,expected_high,expected_low");
        repeat(3) @(negedge clk);
        if(started || observed!=0)$fatal(1,"reset did not stop the timebase");
        resetn=1;
        repeat(5) @(negedge clk);
        anchor=1;
        @(posedge clk); #1;
        if(!started || phase!=HALF-3 || observed!=0)$fatal(1,"anchor did not start the expected phase");

        // Tick 0 is the first valley after the anchor. Each scheduled offer is
        // one edge wide. The offer made at tick 20000 must miss that valley.
        for(int tick=-HALF-2; tick<=LAST_TICK; tick++) begin
            int position, radius;
            bit adopt;
            logic [2:0] ideal_request, edge_request;
            logic [5:0] want, expected;
            @(negedge clk);
            anchor=0;
            request=0;
            if(tick==-1000) begin request=1; seq=1; compare=MID; end
            if(tick==20000) begin request=1; seq=2; compare=STEP; end
            if(tick==45000) begin request=1; seq=3; compare=EXTREMES; end
            if(tick==55000) begin request=1; seq=4; compare=NARROW; end
            if(tick==65000) begin request=1; seq=5; compare=EXACT; end
            if(tick==75000) begin request=1; seq=6; compare=ENDPOINT; end
            permission=(tick>=0 && (tick<33457 || tick>=33600)) ? 7'h7f : 7'h00;
            if(tick==33457 && (observed==0 || phase==HALF-1 || phase==PERIOD-1))
                $fatal(1,"STOP fixture did not start off-peak/off-valley with an active output");

            position=(tick+PERIOD)%PERIOD;
            radius=position<HALF ? position : PERIOD-1-position;
            adopt=(position==0 && queued);
            if(adopt) begin
                expected_seq=queued_seq; expected_compare=queued_compare; queued=0;
            end
            if(request) begin
                if(queued)$fatal(1,"test schedule overwrote a queued compare");
                queued_seq=seq; queued_compare=compare; queued=1;
            end
            if(position==0) ref_enabled=permission[6];
            else if(!permission[6]) ref_enabled=0;
            for(int leg=0; leg<3; leg++) begin
                ideal_request[leg]=(radius<int'(expected_compare[13*leg+:13]));
                want[3+leg]=ref_enabled && ideal_request[leg];
                want[leg]=ref_enabled && !ideal_request[leg];
            end
            for(int channel=0; channel<6; channel++) begin
                if(want[channel] && !previous_want[channel]) desired_since[channel]=tick;
                expected[channel]=want[channel] && tick-desired_since[channel]>=DEAD;
            end

            @(posedge clk);
            edge_request=requested;
            #1;
            if(phase!=position || peak!=(position==HALF-1) || valley!=(position==PERIOD-1))
                $fatal(1,"carrier phase/marker mismatch tick=%0d",tick);
            if(accepted!=request || applied!=adopt || pending!=queued ||
                active_seq!=expected_seq || active_compare!=expected_compare)
                $fatal(1,"three-phase transaction mismatch tick=%0d seq=%0d expected=%0d",tick,active_seq,expected_seq);
            if(edge_request!==ideal_request)
                $fatal(1,"center-aligned request mismatch tick=%0d",tick);
            for(int channel=0; channel<6; channel++)
                if(observed[channel]!==expected[channel])
                    $fatal(1,"PWM_SCOREBOARD_MISMATCH mutation=%0d tick=%0d phase=%0d leg=%0d high_side=%0d actual=%b expected=%b",
                           MUTATION,tick,position,channel%3,channel>=3,observed[channel],expected[channel]);
            if((observed[5:3] & observed[2:0])!=0)$fatal(1,"complementary overlap");
            $fdisplay(log_file,"%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d",
                      tick,position,active_seq,ref_enabled,observed[5:3],observed[2:0],expected[5:3],expected[2:0]);
            previous_want=want;
        end

        @(negedge clk);
        if(observed==0)$fatal(1,"fault fixture had no active output");
        #1; inhibit=1; #1;
        if(observed!=0 || active_seq!=0 || pending)$fatal(1,"asynchronous fault did not revoke outputs and compare");
        resetn=0; #1;
        if(started || observed!=0)$fatal(1,"reset did not stop PWM");
        $fclose(log_file);
        if(MUTATION!=0)$fatal(1,"injected fault escaped the scoreboard");
        $display("MOTOR_PWM_CARRIER_PASS complete_periods=9 stop_phase=3457 rearm_valley=40000 six_outputs=1");
        $finish;
    end
    initial begin #1100000; $fatal(1,"PWM verification timeout"); end
endmodule
