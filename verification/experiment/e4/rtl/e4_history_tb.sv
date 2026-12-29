`timescale 1ns/1ps
// Faster than control cadence to exercise the ring and AXI independently.
// The integrated chain separately checks the actual P2509 producer.
module e4_history_tb(output bit passed);
    bit clk=0, rst_n=0, publish=0, arvalid=0, rready=0;
    always #5 clk=~clk;
    logic [11:0] addr;
    logic [82*32-1:0] payload;
    wire [31:0] rdata;
    wire [1:0] rresp;
    wire arready, rvalid;
    e4_history_axi dut(.clk(clk), .rst_n(rst_n), .publish_i(publish), .payload_i(payload),
        .epoch_i(32'h41374301), .s_axi_araddr(addr), .s_axi_arvalid(arvalid),
        .s_axi_arready(arready), .s_axi_rdata(rdata), .s_axi_rresp(rresp),
        .s_axi_rvalid(rvalid), .s_axi_rready(rready));

    function automatic logic [31:0] sample(input integer n);
        return 32'hfffffe0c + 32'(n*500);
    endfunction
    function automatic logic [31:0] word_value(input integer n, k);
        case(k)
            3: return sample(n);
            4: return 32'(n*5000);
            5: return 0;
            default: return n*1000+k;
        endcase
    endfunction
    task automatic write_row(input integer n);
        for (int k=0;k<82;k++) payload[32*k+:32]=word_value(n,k);
        publish=1;
        @(negedge clk);
        publish=0;
    endtask
    task automatic read_word(input logic [11:0] a, input logic [31:0] expected, input bit stall=0);
        addr=a;
        arvalid=1;
        #0.001;
        while (!arready) @(negedge clk);
        @(negedge clk);
        arvalid=0;
        while (!rvalid) @(negedge clk);
        if (stall) repeat (4) begin
            if (!rvalid || arready || rdata!==expected) $fatal(1,"stalled diagnostic row changed");
            @(negedge clk);
        end
        if (rdata!==expected || rresp!==0)
            $fatal(1,"history address %h expected %h actual %h resp %b",a,expected,rdata,rresp);
        rready=1;
        @(negedge clk);
        rready=0;
    endtask
    task automatic fetch(input integer n);
        read_word(12'h800 | (sample(n) & 12'h7fc),n+1);
        read_word('h04,32'h41374301);
        read_word('h08,n==0 ? 3 : 1);
        for (int k=0;k<82;k++) read_word(12+4*k,word_value(n,k));
    endtask
    initial begin
        passed=0;
        addr=0;
        repeat (3) @(negedge clk);
        rst_n=1;
        read_word(12'h800,0);
        read_word('h08,0);
        for (int n=0;n<512;n++) write_row(n);
        read_word(0,512,1);
        read_word('h18,sample(511));
        read_word('h150,word_value(511,81));
        for (int n=0;n<512;n++) fetch(n);
        read_word(12'h800 | (sample(0) & 12'h7fc),1);
        write_row(512);
        read_word('h18,sample(0),1);
        read_word('h150,word_value(0,81));
        fetch(512);
        fetch(1);
        rst_n=0;
        @(negedge clk);
        rst_n=1;
        read_word(12'h800,0);
        read_word('h08,0);
        $display("E4_HISTORY PASS rows=512 payload_words=82 wrap=1 overtake=1 stalled=1 reset=1");
        passed=1;
    end
endmodule
