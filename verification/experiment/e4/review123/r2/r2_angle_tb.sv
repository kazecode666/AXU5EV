// Replay signed QEP with the actual d6 encoder and control angle selectors.
// Data rows are P0, i.e. the bias/fixed bit of the preceding request.
`timescale 1ns/1ps
module r2_angle_tb;
  bit clk, sample_strobe, fixed_angle;
  bit reset=1;
  always #10 clk=~clk;
  logic [31:0] count,zero_count;
  logic signed [63:0] bias,expected,encoder,theta,omega;
  logic [15:0] phase_count;
  logic valid,result_strobe;
  AX04_Angle_Encoder_Angle enc(
    .clk(clk),.clk_enable(1'b1),.reset(reset),.ready(1'b1),.sample_strobe(sample_strobe),
    .count(count),.zero_count(zero_count),.phase_offset_count(16'd0),.direction(1'b0),
    .config_version(32'd0),.theta_q32(encoder),.phase_count(phase_count),
    .valid(valid),.result_strobe(result_strobe),.ce_out(),.version());
  AX04B_Angle_Control_Angle sel(
    .encoder_theta_q32(encoder),.phase_bias_q32(bias),.fixed_theta_q32(64'd0),
    .fixed_angle(fixed_angle),.measured_omega_q24(-64'sd4321),
    .theta_q32(theta),.omega_q24(omega));
  integer fd,n,lat,phase,rc,rows=0;
  initial begin
    fd=$fopen("vectors.txt","r");
    if (!fd) $fatal(1,"missing vectors");
    repeat(4) @(negedge clk);
    reset=0;
    while (!$feof(fd)) begin
      rc=$fscanf(fd,"%d %h %h %d %d %d %d\n",n,count,zero_count,fixed_angle,bias,phase,expected);
      if (rc!=7) $fatal(1,"vector parse %d",rc);
      @(negedge clk); sample_strobe=1;
      @(negedge clk); sample_strobe=0; lat=0;
      while (result_strobe!==1 && lat<45) begin @(posedge clk); #1; lat=lat+1; end
      if (lat!=33 || valid!==1 || phase_count!==phase[15:0] || theta!==expected ||
          omega!==(fixed_angle ? 64'sd0 : -64'sd4321))
        $fatal(1,"row=%d n=%d phase=%d/%d theta=%d/%d omega=%d lat=%d",
          rows,n,phase_count,phase,theta,expected,omega,lat);
      rows=rows+1;
      repeat(5) @(posedge clk);
    end
    if (rows<42001) $fatal(1,"short capture");
    $display("PASS d6 P0 encoder+selector rows=%0d latency=33",rows);
    $finish;
  end
endmodule
