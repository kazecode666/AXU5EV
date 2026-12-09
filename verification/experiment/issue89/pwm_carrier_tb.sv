`timescale 1ns/1ps
// 生产 PWM 逐拍记分板。覆盖占空比端点和两向死区，不驱动外部管脚。
module pwm_carrier_tb;
    logic clk=0, resetn=0, anchor=0, inhibit=0, request=0;
    logic [6:0] permission=0;
    logic [38:0] compare=0;
    logic [31:0] seq=0;
    wire accepted, applied, started, valley, peak;
    wire [31:0] active_seq;
    wire [38:0] active_compare;
    wire [13:0] phase;
    wire [2:0] high, low, requested;
    int index, cycle, log_file, request_high[3], min_lh=10000, min_hl=10000;
    int held[3], held_l[3], off_low[3], off_high[3];
    logic [2:0] previous_high=0, previous_low=0;
    always #5 clk=~clk;
    pwm_three_phase dut(.clk(clk),.resetn(resetn),.fast_inhibit(inhibit),
        .anchor(anchor),.request(request),.request_compare(compare),.request_seq(seq),
        .permission(permission),.accepted(accepted),.applied(applied),.active_seq(active_seq),
        .active_compare(active_compare),.pending(),.started(started),.phase(phase),
        .valley(valley),.peak(peak),.high_o(high),.low_o(low),.high_request(requested));

    task automatic offer(input int n, input logic [38:0] values);
        @(negedge clk);
        seq=n; compare=values; request=1;
        wait(accepted);
    endtask

    task automatic period(input int n, input logic [38:0] values, input bit measure_gap);
        @(posedge clk iff valley);
        #1;
        if (active_seq!=n || active_compare!=values || !applied)
            $fatal(1,"triplet not applied together at valley");
        for(int i=0;i<3;i++) begin
            request_high[i]=0; held[i]=0; held_l[i]=0; off_low[i]=0; off_high[i]=0;
        end
        previous_high=high; previous_low=low;
        for(int k=0;k<10000;k++) begin
            if(k!=0) begin @(posedge clk); #1; end
            if(phase!=k || active_seq!=n || active_compare!=values || (high & low)!=0)
                $fatal(1,"carrier, atomic compare or complementary overlap at %0d",k);
            if(peak!=(k==4999) || valley!=(k==9999))
                $fatal(1,"peak/valley marker at %0d",k);
            for(int i=0;i<3;i++) begin
                int c;
                bit want_h;
                c=int'(values[13*i+:13]);
                want_h=k<c || k>=10000-c;
                if(k!=0 && requested[i]!=(k+1<c || k+1>=10000-c) && k!=9999)
                    $fatal(1,"center-aligned compare at %0d phase %0d",k,i);
                request_high[i]+=int'(want_h);
                if(((high[i] && !want_h) || (low[i] && want_h)))
                    $fatal(1,"wrong output polarity at carrier phase %0d",k);
                if(measure_gap && k!=0) begin
                    if(previous_high[i] && !high[i]) off_high[i]=k;
                    if(previous_low[i] && !low[i]) off_low[i]=k;
                    if(!previous_high[i] && high[i] && off_low[i]) begin
                        if(k-off_low[i]!=100)$fatal(1,"L to H dead-time %0d",k-off_low[i]);
                        if(k-off_low[i]<min_lh)min_lh=k-off_low[i];
                    end
                    if(!previous_low[i] && low[i] && off_high[i]) begin
                        if(k-off_high[i]!=100)$fatal(1,"H to L dead-time %0d",k-off_high[i]);
                        if(k-off_high[i]<min_hl)min_hl=k-off_high[i];
                    end
                end
                held[i]+=int'(high[i]); held_l[i]+=int'(low[i]);
            end
            $fdisplay(log_file,"%0d,%0d,%0d,%0d,%0d",n,k,high,low,active_seq);
            previous_high=high; previous_low=low;
        end
        for(int i=0;i<3;i++) begin
            int c;
            c=int'(values[13*i+:13]);
            if (request_high[i]!=2*c || (c==0 && held[i]!=0) ||
                (c==5000 && held_l[i]!=0) ||
                ((c==1 || c==4999) && (c==1 ? held[i]!=0 : held_l[i]!=0)))
                $fatal(1,"duty boundary/two-clock pulse suppression");
        end
    endtask

    localparam logic [38:0] MID={13'd3500,13'd2500,13'd500};
    initial begin
        log_file=$fopen("pwm_samples.csv","w");
        if(!log_file)$fatal(1,"cannot preserve PWM evidence");
        $fdisplay(log_file,"triplet,phase,high_bits,low_bits,active_sequence");
        repeat(3) @(negedge clk);
        resetn=1;
        repeat(5) @(negedge clk);
        anchor=1;
        wait(started);
        @(negedge clk); anchor=0; permission=7'h7f;
        offer(1,MID); period(1,MID,1);
        @(negedge clk); request=0;
        // Lower permission away from valley. Re-allow only starts at a valley.
        permission=0; @(posedge clk); #1;
        if({high,low}!=0)$fatal(1,"STOP permission did not clear outputs");
        @(negedge clk); permission=7'h7f;
        offer(2,{13'd5000,13'd1,13'd0}); period(2,{13'd5000,13'd1,13'd0},0);
        @(negedge clk); request=0; repeat(2) @(negedge clk);
        offer(3,{13'd1000,13'd0,13'd4999}); period(3,{13'd1000,13'd0,13'd4999},0);
        repeat(300) @(negedge clk);
        if({high,low}==0)$fatal(1,"inhibit stimulus never exercised an active output");
        #1; inhibit=1; #1;
        if({high,low}!=0 || active_seq!=0)$fatal(1,"asynchronous fault did not revoke outputs and compare");
        resetn=0; #1;
        if(started || {high,low}!=0)$fatal(1,"reset did not stop PWM");
        if(min_lh!=100 || min_hl!=100)$fatal(1,"both switching directions required");
        $fclose(log_file);
        $display("MOTOR_PWM_CARRIER_PASS periods=3 clocks=30000 min_lh_cycles=%0d min_hl_cycles=%0d",min_lh,min_hl);
        $finish;
    end
    initial begin #1000000; $fatal(1,"PWM verification timeout"); end
endmodule
