`timescale 1ns/1ps
module peak_tb #(parameter bit EMBEDDED=0);
    ax03c_an706_observer #(.MBDL4(1)) dut();
    logic [2:0] valid;
    logic [31:0] a,b,c;
    initial begin
        force dut.observed_phase_valid = valid;
        force dut.measured_ia = a;
        force dut.measured_ib = b;
        force dut.measured_ic = c;
        valid = 7;
        for(int lane=0;lane<3;lane++) begin
            for(int sign=-1;sign<=1;sign+=2) begin
                for(int offset=-1;offset<=1;offset++) begin
                    a=0; b=0; c=0;
                    case(lane)
                        0: a=sign*(25165824+offset);
                        1: b=sign*(25165824+offset);
                        2: c=sign*(25165824+offset);
                    endcase
                    #2;
                    if (dut.ax04b_frame_data_o[287:260] !== (28'h8000000+25165824+offset))
                        $fatal(1,"phase magnitude or frame packing");
                    if (EMBEDDED && dut.current_over !== (offset>=0))
                        $fatal(1,"E4 signed threshold");
                end
            end
        end
        a=32'h80000000; #2;
        if(dut.current_sample !== 28'hfffffff) $fatal(1,"abs overflow");
        if (EMBEDDED && !dut.current_over) $fatal(1,"E4 saturating magnitude");
        valid=3; #2;
        if(dut.current_sample !== 0) $fatal(1,"invalid phase");
        $display("PEAK_PASS lanes=3 signed_limits=18 overflow=1 invalid=1");
        if (!EMBEDDED) $finish;
    end
endmodule
