`timescale 1ns/1ps
module limits_tb;
    ax04b_realtime_axi #(.SELFTEST(0), .AN706_PROFILE(1), .MBDL4(1)) dut();
    reg [255:0] packet;
    initial begin
        packet = 0;
        force dut.shadow_ref = packet;
        for (int sign = -1; sign <= 1; sign += 2) begin
            packet[63:32] = sign * `MC_IQ;
            packet[31:0] = sign * `MC_ID;
            #2;
            if (dut.reference_shape_ok !== 1'b1) $fatal(1,"limit rejected");
            packet[63:32] = sign * (`MC_IQ + 1);
            #2;
            if (dut.reference_shape_ok !== 1'b0) $fatal(1,"Iq overflow accepted");
            packet[63:32] = 0;
            packet[31:0] = sign * (`MC_ID + 1);
            #2;
            if (dut.reference_shape_ok !== 1'b0) $fatal(1,"Id overflow accepted");
        end
        $display("LIMIT_PASS %d %d", `MC_ID, `MC_IQ);
        $finish;
    end
endmodule
