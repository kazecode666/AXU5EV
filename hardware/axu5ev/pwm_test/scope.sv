`timescale 1ns/1ps
// Controller only. No PS bus, driver connector, ADC or synthetic feedback.
module scope_control #(parameter integer TIMEOUT=50000000)(
 input wire clk, resetn, input wire [3:0] command,
 output wire [2:0] hi,lo, output wire running);
 wire beat=command[3], start=command[2];
 wire [1:0] mode=command[1:0];
 reg armed, live, last_beat;
 reg [1:0] selected;
 reg [26:0] remaining;
 wire stop=command==0;
 // Only an explicit zero followed by START can begin a session.
 always @(posedge clk or negedge resetn)
  if(!resetn) begin
   armed<=0; live<=0; selected<=0; remaining<=0; last_beat<=0;
  end else begin
   last_beat<=beat;
   if(stop) begin armed<=1; live<=0; end
   else if(armed && start && mode!=0) begin
    armed<=0; live<=1; selected<=mode; remaining<=TIMEOUT;
   end else begin
    armed<=0;
    if(!start || mode!=selected || remaining<=1) live<=0;
    else if(live) remaining<=beat!=last_beat ? TIMEOUT : remaining-1'b1;
   end
  end
 wire started,accepted,applied,valley;
 wire [31:0] active;
 reg anchor;
 always @(posedge clk) anchor<=resetn;
 reg request;
 reg [31:0] seq;
 reg [2:0] sector;
 // Six equally spaced samples of a centred three-phase reference.
 function automatic [38:0] vector_at(input [2:0] i);
  case(i)
   0: vector_at={13'd4000,13'd1000,13'd2500};
   1: vector_at={13'd2500,13'd1000,13'd4000};
   2: vector_at={13'd1000,13'd2500,13'd4000};
   3: vector_at={13'd1000,13'd4000,13'd2500};
   4: vector_at={13'd2500,13'd4000,13'd1000};
   default: vector_at={13'd4000,13'd2500,13'd1000};
  endcase
 endfunction
 wire [38:0] duty=selected==1 ? {3{13'd2500}} :
                  selected==2 ? {13'd4000,13'd2500,13'd1000} : vector_at(sector);
 always @(posedge clk or negedge resetn)
  if(!resetn) begin request<=0; seq<=1; sector<=0; end
  else if(!live) begin request<=0; seq<=1; sector<=0; end
  else if(applied && request) begin
   request<=0; seq<=seq+1; sector<=sector==5 ? 0 : sector+1'b1;
  end else if(started && !accepted && !applied && (selected==3 || seq==1)) request<=1;
 wire [2:0] h,l;
 pwm_three_phase pwm(.clk(clk),.resetn(resetn),.fast_inhibit(!live),
  .anchor(anchor),.request(request),.request_compare(duty),.request_seq(seq),
  .permission({7{live && (active!=0 || accepted)}}),.started(started),
  .accepted(accepted),.applied(applied),.active_seq(active),.valley(valley),
  .high_o(h),.low_o(l));
 assign running=live && resetn && start && mode==selected && active!=0;
 assign hi=running ? h : 3'b0;
 assign lo=running ? l : 3'b0;
endmodule
