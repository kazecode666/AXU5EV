`timescale 1ns/1ps
// Same observer, realtime AXI and PWM bridge as the E3 block design.
module e3_tb #(parameter integer PROFILE=2);
    an706_chain_tb #(.E3(PROFILE)) d();
    wire rel = PROFILE==1 ? d.e3_pulse : d.drive_rel;
    wire en = PROFILE==2 ? d.e3_pulse : d.drive_en;
    integer clocks=0, assertions=0;
    logic [31:0] value, sid;
    logic permitted=0;

    task automatic verify(input logic ok, input string msg);
        if (ok !== 1'b1) $fatal(1,"E3 %s at %t",msg,$time);
        assertions++;
    endtask

    always @(negedge d.clk) begin
        if (d.rst_n) begin
            if ({d.j16_high,d.j16_low,d.pwm_enable,d.f_reset_n,d.armed,d.drive_rel,d.drive_en}
                !== 11'b00000001000) $fatal(1,"unselected outputs");
            if (!permitted && {en,rel} !== 0) $fatal(1,"automatic activation");
            if (d.e3_pulse) begin
                if (!d.ctrl_pin || d.fast_fault || !d.inhibit || {en,rel} != PROFILE)
                    $fatal(1,"unexpected active output");
                clocks++;
            end
        end
    end

    task automatic feedback(input logic [3:0] expected);
        wait (d.irq);
        d.read_rt('h50,value);
        verify(value[3:0] == expected,"fault word");
        d.read_rt('h30,sid);
        d.read_rt('h10,value);
        d.put(1,'h80,value);
        verify(!d.irq,"exact ACK");
    endtask

    task automatic prepare;
        d.rst_n=0; d.locked=0; d.erri_n=1; d.erru_n=1;
        repeat(5) @(negedge d.clk);
        verify(!d.e3_pulse && !d.ctrl_pin,"reset");
        d.rst_n=1; d.locked=1; permitted=0;
        d.read_rt(0,value);
        verify(value==32'h45335000+PROFILE,"profile ID");
        feedback(4);
        d.put(1,'h90,1);
        feedback(8); feedback(8);
        d.read_rt('h58,value);
        verify(value==96 && d.ctrl_pin && !d.e3_pulse,"feedback alone");
    endtask

    task automatic start;
        prepare();
        clocks=0;
        permitted=1;
        d.put(1,'h94,sid);
        d.read_rt('h58,value);
        verify(value==(224 | PROFILE) && d.e3_pulse,"single request");
    endtask

    task automatic recovered(input integer reason);
        permitted=0;
        d.erri_n=1; d.erru_n=1; d.locked=1;
        repeat (5) @(negedge d.clk);
        d.read_rt('h58,value);
        verify(!d.e3_pulse && value[7] && value[11:8]==reason,"sticky cause");
        d.put(1,'h84,1);
        d.put(1,'h90,1);
        feedback(8); feedback(8);
        d.put(1,'h94,sid);
        verify(!d.e3_pulse,"reopen cannot replay");
    endtask

    initial begin
        // No drive permits from legacy ARM/CLEAR or an old E3 ticket.
        prepare();
        d.put(1,'h84,2); d.put(1,'h84,4);
        d.put(1,'h94,sid-250000);
        recovered(7);
        prepare();
        d.erri_n=0;
        feedback(13);
        d.put(1,'h94,sid);
        d.erru_n=0; feedback(15);
        d.erri_n=1; feedback(14);
        recovered(7);
        prepare();
        d.erri_n=0; #2; d.erri_n=1;
        feedback(8); feedback(8);
        d.put(1,'h94,sid);
        recovered(7);
        start();
        d.put(1,'h84,1);
        verify(!d.ctrl_pin && !d.e3_pulse,"STOP clears shared buffer");
        recovered(1);
        start();
        d.put(1,'h90,0);
        recovered(1);
        for (int k=0;k<3;k++) begin
            start();
            #3;
            case (k)
                0: d.erri_n=0;
                1: d.erru_n=0;
                2: d.locked=0;
            endcase
            #1;
            verify(!d.e3_pulse,"asynchronous veto before next clock");
            recovered(2);
        end
        start();
        d.rst_n=0; #1;
        verify(!d.e3_pulse,"reset immediately");
        start();
        // R5 stopped: leave an IRQ pending until the next publication.
        wait(d.irq); repeat(5002) @(negedge d.clk);
        verify(!d.e3_pulse,"missed ACK");
        d.read_rt('h10,value); d.put(1,'h80,value);
        recovered(3);
        start();
        force d.adc.ax04b_frame_o=0;
        repeat(5002) @(negedge d.clk);
        release d.adc.ax04b_frame_o;
        recovered(4);
        if (PROFILE==2) begin
            // Neither raw error line is asserted. Invalid diagnostics alone,
            // then a corrupt slot identity, must each revoke a live request.
            start();
            force d.adc.fault_diag_ready=0;
            feedback(0);
            verify(!d.fast_fault && !d.e3_pulse,"lost feedback validity");
            release d.adc.fault_diag_ready;
            recovered(4);
            start();
            force d.frame[31:0]=32'hffffffff;
            feedback(8);
            verify(!d.fast_fault && !d.e3_pulse,"wrong feedback slot");
            release d.frame[31:0];
            recovered(4);
            start();
            repeat(997) feedback(8);
            d.put(1,'h94,sid);
            verify(d.e3_pulse,"before expiry");
            wait(!d.e3_pulse);
            verify(clocks==4990000,"non-renewable expiry");
            // The next IRQ can arrive before the cause read finishes.
            if (d.irq) feedback(8);
            recovered(6);
        end
        $display("AN706_E3 PASS profile=%0d assertions=%0d active_clocks=%0d",PROFILE,assertions,clocks);
        $finish;
    end
    initial begin #120000000; $fatal(1,"E3 simulation timeout"); end
endmodule
