`timescale 1ns/1ps
// Replace only the two vendor IPs. Exercise the actual board wrapper.
module scope_clk(input wire clk_in1_p,clk_in1_n,output wire clk_out1,locked);
 assign clk_out1=clk_in1_p;
 assign locked=clk_in1_n;
endmodule
module scope_vio(input wire clk,probe_in0,output wire [3:0] probe_out0);
 assign probe_out0=scope_tb.cmd;
endmodule
module scope_tb;
 reg clk=0,rst=0;
 always #5 clk=!clk;
 reg [3:0] cmd=5;
 wire [2:0] h,l;
 wire run;
 wire [4:0] controls;
 pwm_test_top board(clk,rst,h,l,controls[4],controls[3],controls[2],controls[1],controls[0]);
 defparam board.control.TIMEOUT=65000;
 assign run=board.scope_running;
 always @(negedge clk)
  if(controls!==5'b00100) $fatal(1,"external controls");
 reg [7:0] flags=0;
 reg stop=0,good=1,valid=1;
 wire [3:0] intent;
 t11_sequence seq(clk,rst,stop,valid,good,flags,intent);
 task stage(input [7:0] f,input [3:0] expected);
  flags=f; repeat(2) @(negedge clk);
  if(intent!==expected) $fatal(1,"sequence %h %h",flags,intent);
 endtask
 task quiet;
  if({run,h,l}!==0) $fatal(1,"unexpected PWM");
 endtask
 integer i,j,k;
 integer highs[0:2], lows[0:2], rise[0:2], fall[0:2], gaps[0:2];
 reg [2:0] prevh,prevl;
 reg [38:0] last;
 task fixed_mode(input [3:0] c);
  cmd=0; repeat(3) @(negedge clk); cmd=c;
  wait(run); repeat(10000) @(negedge clk);
  for(i=0;i<3;i=i+1) begin
   highs[i]=0;lows[i]=0;rise[i]=0;fall[i]=0;gaps[i]=0;
  end
  prevh=h;prevl=l;
  for(j=1;j<=30000;j=j+1) begin
   @(negedge clk);
   if(!run || |(h&l)) $fatal(1,"overlap/stop");
   for(i=0;i<3;i=i+1) begin
    highs[i]+=h[i]; lows[i]+=l[i];
    if(prevh[i] && !h[i]) fall[i]=j;
    if(prevl[i] && !l[i]) rise[i]=j;
    if(h[i] && !prevh[i] && rise[i]) begin
     if(j-rise[i]!=100) $fatal(1,"H dead"); gaps[i]++;
    end
    if(l[i] && !prevl[i] && fall[i]) begin
     if(j-fall[i]!=100) $fatal(1,"L dead"); gaps[i]++;
    end
   end
   prevh=h;prevl=l;
  end
  for(i=0;i<3;i=i+1) begin
   k=c==5 ? 5000 : 2000+3000*i;
   if(highs[i]!=3*(k-100) || lows[i]!=3*(9900-k) || gaps[i]<5) $fatal(1,"width");
   $display("mode=%d phase=%d H=%d L=%d gaps=%d",c,i,highs[i]/3,lows[i]/3,gaps[i]);
  end
  cmd=0; @(negedge clk); quiet();
 endtask
 initial begin
  repeat(10) @(negedge clk);rst=1;repeat(12000) @(negedge clk);quiet();
  stage(8'h7a,0);stage(0,0);stage('h18,1);stage('h38,3);stage('h3a,7);
  stop=1;stage('h3a,0);stop=0;stage('h3a,0);stage(0,0);stage('hc0,8);
  stage(0,0);stage('h18,1);good=0;stage('h18,0);good=1;stage('h18,0);
  fixed_mode(5);fixed_mode(6);
  cmd=5;wait(run);@(negedge clk);cmd=6;@(negedge clk);quiet();
  cmd=5;repeat(12000) @(negedge clk);quiet();
  cmd=0;repeat(3) @(negedge clk);
  cmd=7;wait(run);@(negedge clk);last=board.control.pwm.active_compare;
  for(j=1;j<=70100;j++) begin
   @(negedge clk);
   if(j%20000==0) cmd[3]=!cmd[3];
   if(!run || |(h&l)) $fatal(1,"dynamic");
   if(last!=board.control.pwm.active_compare) begin
    if(board.control.pwm.phase!=0 || j%10000!=0) $fatal(1,"phase");
    last=board.control.pwm.active_compare;
   end else if(j%10000==0) $fatal(1,"missing update");
  end
  repeat(65001) @(negedge clk);quiet();cmd[3]=!cmd[3];repeat(11000) @(negedge clk);quiet();
  cmd=0;repeat(3) @(negedge clk);cmd=5;wait(run);rst=0;#2;quiet();
  repeat(3) @(negedge clk);rst=1;repeat(11000) @(negedge clk);quiet();
  $display("T11_SCOPE_AND_SEQUENCE_PASS");$finish;
 end
 initial #5000000 $fatal(1,"timeout");
endmodule
