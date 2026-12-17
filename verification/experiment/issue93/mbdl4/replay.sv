// R5 packets captured at adoption, one encoder operation per packet.
`timescale 1ns/1ps
module replay;
    bit clk, reset, strobe;
    always #10 clk = !clk;
    logic [31:0] raw, origin, rev, id, iq, wl, wh, bl, bh, flags, version;
    wire signed [63:0] encoder, theta;
    wire valid, done;
    AX04_Angle_Encoder_Angle angle(.clk(clk),.reset(reset),.clk_enable(1'b1),
        .sample_strobe(strobe),.count(raw),.ready(1'b1),.zero_count(origin),
        .phase_offset_count(16'd0),.direction(rev[0]),.config_version(32'd0),
        .theta_q32(encoder),.valid(valid),.result_strobe(done));
    AX04B_Angle_Control_Angle select_angle(.encoder_theta_q32(encoder),
        .phase_bias_q32({bh,bl}),.fixed_theta_q32(64'sd0),.fixed_angle(flags[0]),
        .measured_omega_q24({wh,wl}),.theta_q32(theta));
    int fd, n, fixed_frames, normal_frames, fields;
    longint signed expected, error_counts;
    int signed delta;
    localparam longint TURN = 64'sd26986075409;
    initial begin
        for(int k=0;k<2;k++) begin
            reset=1; repeat(3) @(negedge clk); reset=0;
            fd=$fopen(k==0 ? "packets0.hex" : "packets1.hex","r");
            if (!fd) $fatal(1,"missing trace");
            n=0;fixed_frames=0;normal_frames=0;
            while(!$feof(fd)) begin
                fields=$fscanf(fd,"%h %h %h %h %h %h %h %h %h %h %h\n",
                    raw,origin,rev,id,iq,wl,wh,bl,bh,flags,version);
                if (fields!=11 || rev!=k || flags[7:1]!=7'h1d) $fatal(1,"bad packet %0d",n);
                strobe=1; @(negedge clk); strobe=0;
                repeat(40) begin
                    @(negedge clk);
                    if(done) break;
                end
                if (!done || !valid || $isunknown({encoder,theta})) $fatal(1,"no angle");
                delta = k==0 ? raw-origin : origin-raw;
                expected = (longint'(delta%30000+30000)%30000 * TURN + 15000)/30000;
                error_counts = encoder - expected;
                if(error_counts < -2 || error_counts > 2) $fatal(1,"encoder %d %d",encoder,expected);
                // The fixture moves by 128 counts during ramp, then holds until mode changes.
                if(flags[0]) begin
                    fixed_frames++;
                    if(theta!=0 || normal_frames!=0) $fatal(1,"fixed");
                end else begin
                    normal_frames++;
                    if(delta!=(k==0 ? 128 : -128) || (theta>2 && theta<TURN-2))
                        $fatal(1,"discontinuous exit %d %d %d",delta,theta,n);
                end
                n++;
            end
            $fclose(fd);
            if (fixed_frames!=42000 || normal_frames<10) $fatal(1,"incomplete");
            $display("R5_ANGLE_PASS reverse=%d packets=%d fixed=%d normal=%d",k,n,fixed_frames,normal_frames);
        end
        $finish;
    end
endmodule
