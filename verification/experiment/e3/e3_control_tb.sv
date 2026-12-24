`timescale 1ns/1ps
// All three action pins on the same cable. No forced internal state.
module e3_control_tb;
    an706_chain_tb #(.E3(3)) d();
    wire [2:0] pins = {!d.e3_reset_n,d.e3_en,d.e3_rel};
    integer assertions=0, reset_clocks=0, falling=0;
    logic [2:0] allowed=0;
    logic [31:0] sid, data;

    task automatic verify(input logic ok, input string msg);
        if (ok !== 1'b1) $fatal(1,"E3 %s at %t",msg,$time);
        assertions++;
    endtask

    always @(negedge d.clk) if (d.rst_n) begin
        if ({d.j16_high,d.j16_low,d.pwm_enable,d.armed} !== 8'd0)
            $fatal(1,"PWM or ARM");
        if (pins !== 0 && (pins !== allowed || !d.ctrl_pin || !d.inhibit))
            $fatal(1,"automatic or overlapping actions");
        if (!d.e3_reset_n) reset_clocks++;
    end
    always @(negedge d.e3_reset_n) if (d.rst_n) begin
        if (allowed != 4) $fatal(1,"unexpected clear edge");
        falling++;
    end

    task automatic sample_word(input logic [3:0] expected);
        wait (d.irq);
        d.read_rt('h50,data);
        verify(data[3:0] == expected,"true synchronized fault word");
        d.read_rt('h30,sid);
        d.read_rt('h10,data);
        d.put(1,'h80,data);
    endtask

    task automatic open_buffer(input logic low);
        d.erri_n=!low;
        verify(!d.ctrl_pin && pins==0,"idle before shared enable");
        d.put(1,'h90,1);
        sample_word(low ? 13 : 8);
        sample_word(low ? 13 : 8);
        d.read_rt('h58,data);
        verify(d.ctrl_pin && pins==0 && data[7:0]==96,"stable feedback alone");
    endtask

    task automatic stop;
        d.put(1,'h84,1);
        verify(pins==0 && d.ctrl_pin,"idle actions before disabling OE");
        allowed=0;
        repeat(12) @(negedge d.clk);
        d.read_rt('h58,data);
        verify(!d.ctrl_pin && data[7:0]==0,"STOP idle");
    endtask

    initial begin
        repeat(6) @(negedge d.clk);
        verify(pins==0 && !d.ctrl_pin,"power-on reset");
        d.rst_n=1; d.locked=1; d.erru_n=1;
        d.read_rt(0,data);
        verify(data==32'h45335003,"full control identity");
        sample_word(4);
        open_buffer(0);
        allowed=1;
        d.put(1,'h94,sid);
        verify(pins==1,"RELCON only");
        d.put(1,'h98,sid); d.put(1,'h9c,sid);
        verify(pins==1 && falling==0,"other writes cannot overlap");
        stop();
        open_buffer(0);
        allowed=2;
        d.put(1,'h98,sid);
        verify(pins==2,"ENCON only");
        d.erru_n=0; #1;
        verify(pins==0,"asynchronous fault");
        allowed=0; d.erru_n=1;
        sample_word(8); sample_word(8);
        d.put(1,'h94,sid);
        verify(pins==0,"no reactivation after recovery");
        stop();
        for (int i=0;i<2;i++) begin
            open_buffer(1);
            d.put(1,i==0 ? 'h94 : 'h98,sid);
            d.read_rt('h58,data);
            verify(pins==0 && data[11:8]==7,"latched error rejects power command");
            stop();
        end
        // Reset may address a latched fault. Its rising edge must not ARM.
        open_buffer(1);
        allowed=4;
        d.put(1,'h9c,sid);
        verify(pins==4,"reset low only");
        d.put(1,'h9c,sid);
        wait(d.e3_reset_n); @(negedge d.clk);
        verify(reset_clocks==5000 && falling==1,"one non-renewable reset pulse");
        d.read_rt('h58,data);
        verify(data[11:8]==6 && data[7] && pins==0,"local reset expiry");
        // The next P300 publication precedes the end of the 5000-clock
        // pulse. Acknowledge that still-latched sample before recovery.
        verify(d.irq,"pre-release IRQ pending");
        sample_word(13);
        d.erri_n=1; allowed=0;
        sample_word(8); sample_word(8);
        d.put(1,'h98,sid);
        verify(pins==0,"no auto-enable after clear");
        stop();
        open_buffer(0);
        allowed=4;
        d.put(1,'h9c,sid);
        verify(pins==4,"reset with no latch");
        stop();
        verify(falling==2,"no extra clear edge");
        open_buffer(0);
        allowed=2;
        d.put(1,'h98,sid);
        verify(pins==2,"new manual request");
        d.rst_n=0; #1;
        verify(pins==0 && !d.ctrl_pin,"global reset idle");
        repeat(5) @(negedge d.clk);
        allowed=0; d.rst_n=1;
        sample_word(4);
        verify(pins==0 && !d.ctrl_pin && falling==2,"recovery");
        $display("AN706_E3 PASS profile=3 assertions=%0d reset_clocks=5000",assertions);
        $finish;
    end
    initial begin #5000000; $fatal(1,"E3 timeout"); end
endmodule
