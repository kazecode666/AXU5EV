`timescale 1ns/1ps
// Applied AX04B references only. Stages describe requests, never relay feedback.
// No presumed mechanical settling delay. Each step needs a new operator request.
module t11_sequence(
 input wire clk, rst_n, stop, valid_ref, frame_ok,
 input wire [7:0] flags,
 output wire [3:0] intent);
 localparam OFF=0, REL=1, EN=2, RUN=3, TRIP=4;
 reg [2:0] state;
 wire [2:0] request_bits={flags[1],flags[5],flags[4]};
 wire safe=valid_ref && frame_ok && !stop && rst_n;
 wire idle=request_bits==0;
 wire reset_request=flags[6] && idle && flags[7];
 always @(posedge clk) begin
  if(!rst_n || stop || !valid_ref || !frame_ok) state<=TRIP;
  else if(idle) state<=OFF;
  else if(flags[6] || flags[7] || !flags[3]) state<=TRIP;
  else case(state)
   OFF: state<=request_bits==1 ? REL : TRIP;
   REL: state<=request_bits==1 ? REL : request_bits==3 ? EN : TRIP;
   EN:  state<=request_bits==3 ? EN : request_bits==7 ? RUN : TRIP;
   RUN: state<=request_bits==7 ? RUN : TRIP;
   default: state<=TRIP;
  endcase
 end
 wire enabled=safe && !flags[6] && !flags[7] && flags[3] && flags[4];
 assign intent={safe && state==OFF && reset_request,
    enabled && state==RUN && flags[5] && flags[1],
    enabled && (state==EN || state==RUN) && flags[5],
    enabled && (state==REL || state==EN || state==RUN)};
endmodule
