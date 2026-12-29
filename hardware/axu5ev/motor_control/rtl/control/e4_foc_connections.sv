`timescale 1ns/1ps
`ifdef E4_CONTROL
// E4 interconnect for the sealed T06 subsystem ports. No changes to any
// generated source. Keep the DUT's clock enables, register counts, monitor
// taps and Q30 port encoding; select the source *before* the generated
// voltage limiter. Reference words and mode are held for all 5000 clocks.
module e4_foc_connections (
    input wire clk, reset, reset_FOC_DUT_tc, clk_enable, voltage_mode,
    input wire signed [31:0] ia, ib, ic, id_ref, iq_ref,
    input wire signed [39:0] theta_e, omega_e,
    input wire PI_Reset_EN,
    input wire [31:0] Vdc,
    output wire ce_out,
    output wire [31:0] duty_u_cmd, duty_v_cmd, duty_w_cmd,
    output wire signed [63:0] obs_id, obs_iq, obs_ud, obs_uq, obs_ud_raw, obs_uq_raw
);
    wire enb, first, last;
    AX04_FOC_FOC_DUT_tc timing (
        .clk(clk), .reset(reset), .reset_FOC_DUT_tc(reset_FOC_DUT_tc), .clk_enable(clk_enable),
        .enb(enb), .enb_1_1_1(ce_out), .enb_1_5000_1(first), .enb_1_5000_0(last));
    // The enclosing frame holds theta_e from the half-cycle before first,
    // so both transforms have the same angle without a second sample.
    wire signed [63:0] alpha, beta, park_d, park_q, id, iq;
    AX04_FOC_Clark clarke (.clk(clk), .reset(reset), .enb(enb),
        .ia(ia), .ib(ib), .ic(ic), .ialpha(alpha), .ibeta(beta));
    AX04_FOC_Park park (.clk(clk), .reset(reset), .enb(enb),
        .enb_1_5000_1(first), .enb_1_5000_0(last),
        .A(alpha), .B(beta), .C(theta_e), .O1(park_d), .O2(park_q));
    e4_align_delay #(4) park_d_align (clk,reset,enb,park_d,id);
    e4_align_delay #(4) park_q_align (clk,reset,enb,park_q,iq);

    wire signed [63:0] pi_d, pi_q, du_d, du_q, du_d_z, du_q_z;
    e4_align_delay #(1) feedback_d (clk,reset,enb,du_d,du_d_z);
    e4_align_delay #(1) feedback_q (clk,reset,enb,du_q,du_q_z);
    // A voltage command must never be presented to either current PI.
    wire clear_pi = PI_Reset_EN || voltage_mode;
    AX04_FOC_Id d_loop (.clk(clk), .reset(reset), .enb(enb), .enb_1_5000_1(first),
        .id_ref(voltage_mode ? 32'sd0 : id_ref), .id(id), .iq(iq), .we(omega_e),
        .du_d_z(du_d_z), .PI_Reset_EN(clear_pi), .ud_raw(pi_d));
    AX04_FOC_Iq q_loop (.clk(clk), .reset(reset), .enb(enb), .enb_1_5000_1(first),
        .Iq_ref(voltage_mode ? 32'sd0 : iq_ref), .id(id), .iq(iq), .we(omega_e),
        .du_q_z(du_q_z), .PI_Reset_EN(clear_pi), .uq_raw(pi_q));

    // Signed Q24 -> Q40 is exact. This switch bypasses all PI/feedforward
    // terms, while feedback measurement and hardware trips stay live.
    wire signed [63:0] test_d = {{16{id_ref[31]}},id_ref,16'b0};
    wire signed [63:0] test_q = {{16{iq_ref[31]}},iq_ref,16'b0};
    wire signed [63:0] raw_d = voltage_mode ? test_d : pi_d;
    wire signed [63:0] raw_q = voltage_mode ? test_q : pi_q;
    wire signed [63:0] ud, uq, ua, ub, ua_aligned, ub_aligned;
    reg [31:0] bus_z;
    always @(posedge clk)
        if (reset) bus_z <= 0;
        else if (enb) bus_z <= Vdc;
    AX04_FOC_dq_voltage_limiter limiter (.clk(clk), .reset(reset), .enb(enb),
        .enb_1_5000_1(first), .ud_raw(raw_d), .uq_raw(raw_q), .Vdc_V(bus_z),
        .ud_lim(ud), .uq_lim(uq), .du_d_z(du_d), .du_q_z(du_q));
    AX04_FOC_InversePark inverse (.clk(clk), .reset(reset), .enb(enb),
        .enb_1_5000_1(first), .enb_1_5000_0(last),
        .A(ud), .B(uq), .C(theta_e), .O1(ua), .O2(ub));
    e4_align_delay #(2) inverse_a (clk,reset,enb,ua,ua_aligned);
    e4_align_delay #(2) inverse_b (clk,reset,enb,ub,ub_aligned);
    wire signed [63:0] du, dv, dw, du_z, dv_z, dw_z;
    AX04_FOC_SVPWMG svpwm (.clk(clk), .reset(reset), .enb(enb),
        .Valpha(ua_aligned), .Vbeta(ub_aligned), .Vdc_V(Vdc),
        .duty_u_cmd(du), .duty_v_cmd(dv), .duty_w_cmd(dw));
    e4_align_delay #(1) duty_u (clk,reset,enb,du,du_z);
    e4_align_delay #(1) duty_v (clk,reset,enb,dv,dv_z);
    e4_align_delay #(1) duty_w (clk,reset,enb,dw,dw_z);

    // T06 port conversion: saturating unsigned Q30, nearest, ties even.
    function automatic [31:0] port_q30(input [63:0] q40);
        if (q40[63]) port_q30 = 0;
        else if (|q40[62:42] || &q40[41:10]) port_q30 = '1;
        else port_q30 = q40[41:10] + (q40[9] && (q40[10] || |q40[8:0]));
    endfunction
    assign duty_u_cmd = port_q30(du_z);
    assign duty_v_cmd = port_q30(dv_z);
    assign duty_w_cmd = port_q30(dw_z);
    e4_align_delay #(302) tap_id (clk,reset,enb,id,obs_id);
    e4_align_delay #(302) tap_iq (clk,reset,enb,iq,obs_iq);
    e4_align_delay #(125) tap_ud (clk,reset,enb,ud,obs_ud);
    e4_align_delay #(125) tap_uq (clk,reset,enb,uq,obs_uq);
    e4_align_delay #(300) tap_raw_d (clk,reset,enb,raw_d,obs_ud_raw);
    e4_align_delay #(299) tap_raw_q (clk,reset,enb,raw_q,obs_uq_raw);
endmodule

module e4_align_delay #(parameter integer N=1) (
    input wire clk, reset, enb,
    input wire [63:0] value, output wire [63:0] aligned
);
    reg [63:0] pipe [0:N-1];
    always @(posedge clk)
        if (reset) begin
            for (int i=0;i<N;i++) pipe[i] <= 0;
        end else if (enb) begin
            pipe[0] <= value;
            for (int i=1;i<N;i++) pipe[i] <= pipe[i-1];
        end
    assign aligned = pipe[N-1];
endmodule
`endif
