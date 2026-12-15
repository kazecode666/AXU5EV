module pwm_test_top(input wire ref_p,ref_n, output wire [2:0] hi,lo,
 output wire relcon,encon,f_reset_n,ctrl_en,pwm_en);
 wire clk,locked;
 scope_clk clocks(.clk_in1_p(ref_p),.clk_in1_n(ref_n),.clk_out1(clk),.locked(locked));
 (* ASYNC_REG="TRUE" *) reg [2:0] release_pipe=0;
 always @(posedge clk or negedge locked)
  if(!locked) release_pipe<=0; else release_pipe<={release_pipe[1:0],1'b1};
 wire [3:0] scope_command;
 wire scope_running;
 scope_vio scope_ui(.clk(clk),.probe_out0(scope_command),.probe_in0(scope_running));
 scope_control control(.clk(clk),.resetn(release_pipe[2]),.command(scope_command),
   .hi(hi),.lo(lo),.running(scope_running));
 assign {relcon,encon,f_reset_n,ctrl_en,pwm_en}=5'b00100;
endmodule
