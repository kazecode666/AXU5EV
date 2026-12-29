`timescale 1ns/1ps
// Same-clock AXI4-Lite feedback and reference endpoint. The observer, selected
// P0 event, SmartConnect and this endpoint share s_axi_aclk. Raw fast fault is
// an immediate output veto. Its synchronized version is used by the state.
module ax04b_realtime_axi #(
    parameter integer SELFTEST = 1,
    parameter integer ADDR_WIDTH = 12,
    parameter integer FRAME_CYCLES = 5000,
    parameter integer DEADLINE_GUARD_CYCLES = 16,
    parameter integer WATCHDOG_CYCLES = 10000,
    parameter integer AN706_PROFILE = 0,
    parameter integer MBDL4 = 0,
    // 0 legacy, 1 RELCON, 2 ENCON, 3 complete no-bus controls.
    parameter integer E3_PROFILE = 0,
    parameter [31:0] SEQ_RESET = 0,
    parameter integer E4_BUS_GAIN = 0,
    parameter integer E4_THRESHOLD = 0,
    parameter integer E4_HASH = 0
) (
    (* X_INTERFACE_INFO = "xilinx.com:signal:clock:1.0 s_axi_aclk CLK" *)
    (* X_INTERFACE_PARAMETER = "XIL_INTERFACENAME s_axi_aclk, ASSOCIATED_BUSIF s_axi, ASSOCIATED_RESET s_axi_aresetn, FREQ_HZ 49999500" *)
    input wire s_axi_aclk,
    (* X_INTERFACE_INFO = "xilinx.com:signal:reset:1.0 s_axi_aresetn RST" *)
    (* X_INTERFACE_PARAMETER = "XIL_INTERFACENAME s_axi_aresetn, POLARITY ACTIVE_LOW" *)
    input wire s_axi_aresetn,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi AWADDR",
       X_INTERFACE_PARAMETER = "XIL_INTERFACENAME s_axi, PROTOCOL AXI4LITE, DATA_WIDTH 32, ADDR_WIDTH 12, READ_WRITE_MODE READ_WRITE, FREQ_HZ 49999500" *)
    input wire [ADDR_WIDTH-1:0] s_axi_awaddr,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi AWPROT" *) input wire [2:0] s_axi_awprot,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi AWVALID" *) input wire s_axi_awvalid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi AWREADY" *) output wire s_axi_awready,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi WDATA" *) input wire [31:0] s_axi_wdata,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi WSTRB" *) input wire [3:0] s_axi_wstrb,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi WVALID" *) input wire s_axi_wvalid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi WREADY" *) output wire s_axi_wready,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi BRESP" *) output reg [1:0] s_axi_bresp,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi BVALID" *) output reg s_axi_bvalid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi BREADY" *) input wire s_axi_bready,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi ARADDR" *) input wire [ADDR_WIDTH-1:0] s_axi_araddr,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi ARPROT" *) input wire [2:0] s_axi_arprot,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi ARVALID" *) input wire s_axi_arvalid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi ARREADY" *) output wire s_axi_arready,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi RDATA" *) output reg [31:0] s_axi_rdata,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi RRESP" *) output reg [1:0] s_axi_rresp,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi RVALID" *) output reg s_axi_rvalid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi RREADY" *) input wire s_axi_rready,
    input wire frame_publish_i,
    input wire [287:0] frame_data_i,
    input wire [322:0] e4_frame_i,
    output wire ch5_relay_o,
    input wire p0_i,
    input wire [31:0] p0_sample_id_i,
    input wire [7:0] drive_status_i,
    output reg [31:0] mechanical_zero_o,
    input wire fast_fault_i,
    input wire invalidate_i,
    (* X_INTERFACE_INFO = "xilinx.com:signal:interrupt:1.0 irq INTERRUPT" *)
    (* X_INTERFACE_PARAMETER = "XIL_INTERFACENAME irq, SENSITIVITY LEVEL_HIGH" *)
    output wire irq_o,
    output reg [255:0] active_reference_o,
    output reg active_valid_o,
    output wire inhibit_o,
    output reg armed_o,
    output reg [31:0] active_target_o,
    output wire ctrl_enable_o,
    input wire e3_buffer_active_i,
    output wire e3_relcon_o, e3_encon_o, e3_reset_n_o,
    output wire ps_revoke_o,
    output wire e3_pulse_o,
    output wire calibration_blocked_o
);
    localparam [1:0] OKAY = 2'b00, SLVERR = 2'b10;
    localparam [31:0] IDENTITY = 32'h41584201;
    localparam [31:0] COMMIT_KEY = 32'h434f4d4d;
    localparam [31:0] SAMPLE_ID_STEP = 32'd500;
`ifdef MC_IQ
    localparam signed [31:0] ID_LIMIT_Q24 = `MC_ID, IQ_LIMIT_Q24 = `MC_IQ;
`else
    localparam signed [31:0] ID_LIMIT_Q24 = 32'sd8388608, IQ_LIMIT_Q24 = 32'sd5033165;
`endif
    localparam [63:0] ELECTRICAL_TURN_Q32 = 64'd26986075409;
    localparam [ADDR_WIDTH-1:0] FRAME_FIRST = 'h30, FRAME_LAST = 'h50,
        ACK = 'h80, CONTROL = 'h84, SHADOW_TARGET = 'h88, COMMIT = 'h8c,
        IO_CTRL = 'h90, REF_FIRST = 'ha0, REF_LAST = 'hbc;
    localparam [31:0] STOP = 1, CLEAR = 2, ARM = 4;
    localparam [2:0] ACCEPT = 1, LATE = 2, BUSY = 3, INCOMPLETE = 4,
        OLD_VERSION = 5, SAFETY = 6;
    localparam integer P0_AGE_WIDTH = $clog2(FRAME_CYCLES+1);
    localparam integer REF_AGE_WIDTH = $clog2(WATCHDOG_CYCLES+1);
    localparam [P0_AGE_WIDTH-1:0] FRAME_LIMIT = FRAME_CYCLES;
    localparam [P0_AGE_WIDTH-1:0] COMMIT_LIMIT = FRAME_CYCLES-DEADLINE_GUARD_CYCLES;
    localparam [REF_AGE_WIDTH-1:0] REF_LIMIT = WATCHDOG_CYCLES;

    reg aw_seen, w_seen;
    reg [ADDR_WIDTH-1:0] awaddr;
    reg [31:0] wdata;
    reg [3:0] wstrb;
    wire write_fire = aw_seen && w_seen && !s_axi_bvalid;
    wire word_write = write_fire && wstrb == 4'hf;
    assign s_axi_awready = s_axi_aresetn && !aw_seen && !s_axi_bvalid;
    assign s_axi_wready = s_axi_aresetn && !w_seen && !s_axi_bvalid;
    assign s_axi_arready = s_axi_aresetn && !s_axi_rvalid;

`ifdef E4_CONTROL
    localparam bit E4_ENABLED = 1;
    // Bind the HWH-visible parameters to the actual compiled comparator.
    localparam bit POWER_BUILD = MBDL4 && AN706_PROFILE && E3_PROFILE == 0 &&
        E4_THRESHOLD > 21810381 && E4_THRESHOLD <= 33554432 &&
        E4_BUS_GAIN > 0 && E4_BUS_GAIN == `E4_U_Q24 &&
        E4_THRESHOLD == `E4_I_TRIP_Q24 && E4_HASH == `MC_HASH;
`else
    localparam bit E4_ENABLED = 0;
    localparam bit POWER_BUILD = 1;
`endif
    reg [129:0] e4_pending;
    reg ch5_mode, ch5_request, ch5_permit, ch5_feedback;
    reg [287:0] pending_frame;
    reg [31:0] pending_seq, event_seq, overrun_count;
    reg pending, overrun, frame_seen;
    reg [287:0] last_observed_frame;
    wire new_event = frame_publish_i && (!frame_seen || frame_data_i != last_observed_frame);
    wire exact_ack = word_write && awaddr == ACK && pending && wdata == pending_seq;
    wire overrun_now = new_event && pending && !exact_ack;

    reg [255:0] shadow_ref, queued_ref;
    reg [31:0] shadow_target, queued_target;
    reg [8:0] shadow_written;
    reg queued, accepted_seen, applied_seen;
    reg [31:0] accepted_version, accepted_target, applied_version;
    reg [2:0] commit_result;
    reg [31:0] p0_id;
    reg p0_seen;
    reg [P0_AGE_WIDTH-1:0] p0_age;
    reg [REF_AGE_WIDTH-1:0] ref_age;
    (* ASYNC_REG = "TRUE" *) reg fault_meta, fault_sync;
    reg inhibit_latched;
    reg qualified_since_revoke;

    function automatic logic hazardous(input [31:0] flags);
        hazardous = flags[1] || flags[4] || flags[5];
    endfunction

    function automatic logic qualified(input [31:0] quality, input [31:0] fault);
        qualified = (&quality[3:0]) && !quality[4] && !fault[0] && !fault[1];
    endfunction

    wire [31:0] ref_flags = shadow_ref[223:192];
    wire [31:0] ref_version = shadow_ref[255:224];
    wire signed [31:0] ref_id_q24 = shadow_ref[31:0], ref_iq_q24 = shadow_ref[63:32];
    wire [31:0] version_delta = ref_version - accepted_version;
    wire recent_version = !accepted_seen || (version_delta != 0 && !version_delta[31]);
    // The transport stays eight words wide. Only E4 voltage references
    // repurpose the d/q words as signed Q24 V. They require a deliberate
    // test angle, PI reset and an active PWM request, never a silent bypass.
    localparam signed [31:0] TEST_V_Q24 = 32'sd8388608; // 0.5 V per axis
    wire voltage_cmd = E4_ENABLED && ref_flags[9];
    wire fixed_test = E4_ENABLED && ref_flags[10];
    wire voltage_ok = fixed_test && ref_flags[2] &&
        ref_id_q24 >= -TEST_V_Q24 && ref_id_q24 <= TEST_V_Q24 &&
        ref_iq_q24 >= -TEST_V_Q24 && ref_iq_q24 <= TEST_V_Q24;
    wire current_ok = ref_id_q24 >= -ID_LIMIT_Q24 && ref_id_q24 <= ID_LIMIT_Q24 &&
        ref_iq_q24 >= -IQ_LIMIT_Q24 && ref_iq_q24 <= IQ_LIMIT_Q24;
    wire reference_shape_ok = ref_flags[31:11] == 0 && (E4_ENABLED || ref_flags[10:8]==0) &&
        (!fixed_test || (ref_flags[0] && ref_flags[1])) &&
        shadow_ref[127:104] == {24{shadow_ref[103]}} &&
        shadow_ref[191:128] < ELECTRICAL_TURN_Q32 &&
        (voltage_cmd ? voltage_ok : current_ok) &&
        !(hazardous(ref_flags) && (ref_flags[6] || !ref_flags[3])) &&
        (!AN706_PROFILE || !ref_flags[6]);
    wire target_ok = p0_seen && !p0_i && p0_age < COMMIT_LIMIT && pending &&
        pending_frame[31:0] == p0_id && shadow_target == p0_id + SAMPLE_ID_STEP;
    wire current_fault = fault_sync;
    reg addr_control_q, addr_io_q, data_stop_q, data_zero_q;
    // 在原 AW/W 接收拍预译码，write_fire 与 STOP 的撤销拍保持原合同。
    wire stop_write = AN706_PROFILE ? write_fire && addr_control_q && data_stop_q :
        word_write && awaddr == CONTROL && wdata == STOP;
    wire io_disabled = AN706_PROFILE ? write_fire && addr_io_q && data_zero_q && ctrl_enable_o :
        word_write && awaddr == IO_CTRL && wdata == 0 && ctrl_enable_o;
    // 送观察器的同步命令事件独立于 invalidate_i，避免撤销组合环。
    assign ps_revoke_o = AN706_PROFILE && (stop_write || io_disabled);
    assign calibration_blocked_o = armed_o || ch5_mode ||
        (queued && hazardous(queued_ref[223:192])) ||
        (active_valid_o && hazardous(active_reference_o[223:192]));
    wire invalid_feedback = new_event && !qualified(frame_data_i[191:160], frame_data_i[287:256]);
    wire hazard_blocked = current_fault || invalid_feedback;
    wire pending_qualified = qualified(pending_frame[191:160], pending_frame[287:256]);
    wire queued_for_p0 = queued && queued_target == p0_sample_id_i &&
        !(hazard_blocked && hazardous(queued_ref[223:192]));
    wire missed_armed_p0 = p0_i && p0_seen && armed_o && !queued_for_p0;
    wire watchdog = accepted_seen && ref_age == REF_LIMIT;
    wire watchdog_entry = accepted_seen && ref_age == REF_LIMIT-1;
    wire commit_shape_ok = wstrb == 4'hf && wdata == COMMIT_KEY && (&shadow_written) && reference_shape_ok;
    wire invalid_commit = write_fire && awaddr == COMMIT && !commit_shape_ok;
    wire cancel_all = invalidate_i || stop_write || io_disabled || overrun_now || missed_armed_p0 || invalid_commit;
    // AN706 的清除、重新 ARM 和危险参考都依赖本 P0 槽内撤销后的证明。
    wire fresh_permission = !AN706_PROFILE ||
        (qualified_since_revoke && last_observed_frame[31:0] == p0_id);
    wire may_clear = POWER_BUILD && !ch5_mode && (!E4_ENABLED || (!armed_o &&
        last_observed_frame[287] && last_observed_frame[286:260] < E4_THRESHOLD)) &&
        frame_seen && qualified(last_observed_frame[191:160], last_observed_frame[287:256]) &&
        p0_age < FRAME_LIMIT && !current_fault && (!AN706_PROFILE || !fast_fault_i) &&
        !invalidate_i && fresh_permission;
    wire accept_commit = !ch5_mode && write_fire && awaddr == COMMIT && commit_shape_ok &&
        !queued && target_ok && recent_version && !cancel_all &&
        (!AN706_PROFILE || (pending_qualified && !current_fault && !fast_fault_i)) &&
        !(hazardous(ref_flags) && (hazard_blocked || !pending_qualified ||
            (AN706_PROFILE && (!fresh_permission || !armed_o || watchdog))));

    // Independent, inhibited calibration. A missing CH5 voltage intentionally
    // invalidates formal FOC frames. Check phase/QEP feedback separately and
    // require the normal IRQ acknowledgements even while the drive is idle.
    wire ch5_frame_ok = frame_data_i[160] && frame_data_i[167] &&
        frame_data_i[259:256] == 4'h8 && frame_data_i[287] &&
        frame_data_i[286:260] < E4_THRESHOLD && &e4_frame_i[66:64] &&
        e4_frame_i[73:68] == 6'b001110 && !e4_frame_i[79];
    wire ch5_safe = E4_ENABLED && POWER_BUILD && s_axi_aresetn &&
        ctrl_enable_o && !ps_revoke_o && !fast_fault_i && !current_fault &&
        !armed_o && inhibit_latched && !overrun_now && p0_age < FRAME_LIMIT &&
        drive_status_i[6:5] == 2'b01 && !e4_frame_i[79] &&
        ch5_feedback && (!new_event || ch5_frame_ok);
    wire ch5_write = E4_ENABLED && word_write && awaddr == 'hd0;
    // PS grants only for the current manual request. No board precharge pin.
    wire permit_write = E4_ENABLED && word_write && awaddr == 'hd8;
    always @(posedge s_axi_aclk) begin
        if (!s_axi_aresetn || !ctrl_enable_o || ps_revoke_o)
            ch5_feedback <= 0;
        else if (new_event) ch5_feedback <= ch5_frame_ok;
        if (!ch5_safe || (ch5_write && wdata == 0)) begin
            ch5_mode <= 0;
            ch5_permit <= 0;
            ch5_request <= 0;
        end else begin
            if (ch5_write && wdata == 1 && drive_status_i[4:0] == 0)
                ch5_mode <= 1;
            if (permit_write && ch5_mode) begin
                ch5_permit <= wdata == 1;
                if (wdata != 1) ch5_request <= 0;
            end
            if (ch5_write && wdata == 3 && ch5_mode && ch5_permit) ch5_request <= 1;
        end
    end
    assign ch5_relay_o = ch5_mode && ch5_request && ch5_permit && ch5_safe;

    // Separate E3 path. The ordinary controller remains inhibited. No ADC,
    // encoder or motion permission is synthesized for a disconnected bus.
    reg ctrl_requested;
    // A software shutdown first idles the command pins. Hold U2/U3 enabled
    // for eight more clocks, independent of bus or foreground progress.
    reg [7:0] buffer_tail;
    always @(posedge s_axi_aclk)
        if (!s_axi_aresetn) buffer_tail <= 0;
        else buffer_tail <= {buffer_tail[6:0],ctrl_requested};
    assign ctrl_enable_o = ctrl_requested || ((E3_PROFILE == 3 || E4_ENABLED) && |buffer_tail);

    // Bit 15 of the observer flags carries the registered immediate veto.
    // Preserve its original cause and sample across ARM loss and STOP.
    reg [1:0] trip_reason;
    reg [31:0] trip_sample;
    reg [26:0] trip_peak;
    // Diagnostic sideband only. Capture once, independently of the PS,
    // trace trigger, STOP, and any subsequent conversion. Decode the phase
    // from the full-width latched samples (the legacy peak saturates at 27 bits).
    reg [95:0] trip_i, trip_raw;
    reg [31:0] trip_vdc;
    reg [4:0] trip_valid;
    reg [1:0] trip_phase;
    function automatic [31:0] magnitude(input [31:0] i);
        magnitude = i[31] ? ~i + 32'd1 : i;
    endfunction
    wire [31:0] mag_a = magnitude(trip_i[31:0]);
    wire [31:0] mag_b = magnitude(trip_i[63:32]);
    wire [31:0] mag_c = magnitude(trip_i[95:64]);
    always @(posedge s_axi_aclk) begin
        if (!s_axi_aresetn || trip_reason != 1) trip_phase <= 0;
        else if (mag_a >= mag_b && mag_a >= mag_c) trip_phase <= 1;
        else if (mag_b >= mag_c) trip_phase <= 2;
        else trip_phase <= 3;
    end
    always @(posedge s_axi_aclk) begin
        if (!s_axi_aresetn || (word_write && awaddr == CONTROL && wdata == CLEAR && may_clear)) begin
            trip_reason <= 0;
            trip_sample <= 0;
            trip_peak <= 0;
            trip_i <= 0;
            trip_raw <= 0;
            trip_vdc <= 0;
            trip_valid <= 0;
        end else if (E4_ENABLED && e4_frame_i[79] && ctrl_enable_o && trip_reason == 0) begin
            trip_reason <= frame_data_i[287] ? 1 : 2;
            trip_sample <= frame_data_i[31:0];
            trip_peak <= frame_data_i[286:260];
            trip_i <= e4_frame_i[225:130];
            trip_raw <= e4_frame_i[321:226];
            trip_vdc <= e4_frame_i[31:0];
            trip_valid <= {e4_frame_i[322],e4_frame_i[67:64]};
        end
        if (!s_axi_aresetn) e4_pending <= 0;
        else if (new_event && (!pending || exact_ack)) e4_pending <= e4_frame_i[129:0];
    end
    wire [7:0] e3_status;
    wire [3:0] e3_reason;
    wire e3_attempt = E3_PROFILE != 0 && word_write &&
        (awaddr == 'h94 || (E3_PROFILE == 3 && (awaddr == 'h98 || awaddr == 'h9c)));
    generate if (E3_PROFILE != 0) begin : e3
        // Revoke immediately on the observer's asynchronously asserted fault.
        // fault_sync stretches a narrow pulse until the running bit is cleared.
        reg [2:0] active;
        wire running = |active;
        reg spent, established, blocked;
        wire [2:0] action = E3_PROFILE == 3 ?
            (awaddr == 'h9c ? 3'b100 : awaddr == 'h98 ? 3'b010 : 3'b001) :
            (E3_PROFILE == 2 ? 3'b010 : 3'b001);
        // A latched low fault is not permission for REL/EN. Only F_Reset
        // can use a stable, valid fault word after explicit human clearance.
        reg [3:0] last_fault;
        wire [3:0] feedback = frame_data_i[259:256];
        wire expected_fault = E3_PROFILE == 3 && last_fault[2];
        wire consistent = feedback[3] && (feedback[2] == (|feedback[1:0])) &&
            feedback[2] == fast_fault_i && feedback[2] == fault_sync;
        (* ASYNC_REG = "TRUE" *) reg [1:0] buffer_ok;
        always @(posedge s_axi_aclk or negedge e3_buffer_active_i)
            if (!e3_buffer_active_i) buffer_ok <= 0;
            else buffer_ok <= {buffer_ok[0],1'b1};
        wire unavailable = E3_PROFILE == 3 && !buffer_ok[1];
        reg [3:0] reason;
        assign e3_reason = reason;
        reg [22:0] remaining;
        reg [13:0] age;
        reg [1:0] history;
        reg [31:0] previous_id;
        wire bad_frame = frame_publish_i && (!new_event || !p0_seen ||
            frame_data_i[31:0] != p0_id ||
            (E3_PROFILE == 3 ? (!consistent || (history != 0 && feedback != last_fault)) :
                               feedback != 4'h8) ||
            (history != 0 && frame_data_i[31:0] != previous_id + SAMPLE_ID_STEP));
        wire fault_change = (E3_PROFILE != 3 || history != 0) &&
            (fast_fault_i != expected_fault || fault_sync != expected_fault);
        wire veto = !s_axi_aresetn || !ctrl_requested || unavailable || fault_change ||
            ps_revoke_o || !inhibit_latched || armed_o ||
            calibration_blocked_o || bad_frame || overrun_now;
        // History restarts on any interruption. At least two consecutive
        // consistent publications without an unacknowledged overrun.
        wire fresh = age < FRAME_CYCLES + 1;
        wire ready = &history && fresh && !veto && !blocked;
        wire [31:0] distance = previous_id - wdata;
        wire grant = ready && (action[2] || !expected_fault) && distance < 500*SAMPLE_ID_STEP;
        // A fault between the PC sample and the AXI write invalidates the
        // session even if feedback recovers. STOP and reopen to requalify.
        always @(posedge s_axi_aclk) begin
            if (!s_axi_aresetn || !ctrl_requested || ps_revoke_o) begin
                established <= 0;
                blocked <= 0;
            end else if (established && (veto || !fresh)) blocked <= 1;
            else if (ready) established <= 1;
            if (!s_axi_aresetn) reason <= 0;
            else if (running) begin
                if (ps_revoke_o || !ctrl_requested) reason <= 1;
                else if (fault_change || unavailable) reason <= 2;
                else if (overrun_now) reason <= 3;
                else if (!fresh || bad_frame) reason <= 4;
                else if (veto) reason <= 5;
                else if (remaining == 1) reason <= 6;
            end else if (!spent && e3_attempt)
                reason <= grant ? 0 : 7;
        end
        always @(posedge s_axi_aclk) begin
            if (veto) begin
                history <= 0;
                previous_id <= 0;
                last_fault <= 0;
                age <= 0;
            end else if (new_event) begin
                history <= {history[0] && fresh,1'b1};
                previous_id <= frame_data_i[31:0];
                last_fault <= feedback;
                age <= 0;
            end else if (fresh) age <= age + 1'b1;
            else history <= 0;

            // Full cable: one attempt per explicit buffer session. An idle
            // interval and two new publications are required before reuse.
            // Legacy one-line profiles keep one attempt per PL reset.
            if (!s_axi_aresetn || (E3_PROFILE == 3 && !ctrl_enable_o)) spent <= 0;
            else if (e3_attempt) spent <= 1;
            if (veto || !fresh) begin
                active <= 0;
                remaining <= 0;
            end else if (running) begin
                remaining <= remaining - 1'b1;
                if (remaining == 1) active <= 0;
            end else if (!spent && e3_attempt && grant) begin
                active <= action;
                remaining <= action[2] ? 23'd5000 : 23'd4990000;
            end
        end
        // In full-cable mode STOP clears active on the write edge. Avoid
        // a second edge from a combinational decode racing that register.
        wire permit = s_axi_aresetn && ctrl_requested && !unavailable &&
            (E3_PROFILE == 3 || !ps_revoke_o);
        wire healthy = permit && !fast_fault_i && !fault_sync;
        assign e3_relcon_o = active[0] && healthy;
        assign e3_encon_o = active[1] && healthy;
        // Do not gate the low pulse with an asynchronous fault level:
        // its release is itself a command edge. Veto synchronously above.
        assign e3_reset_n_o = !(active[2] && permit);
        assign e3_pulse_o = e3_relcon_o || e3_encon_o;
        assign e3_status = {spent, ready, ctrl_requested,
            2'b0, !e3_reset_n_o, e3_encon_o, e3_relcon_o};
    end else begin : no_e3
        assign e3_reason = 0;
        assign e3_status = 0;
        assign e3_pulse_o = 0;
        assign e3_relcon_o = 0;
        assign e3_encon_o = 0;
        assign e3_reset_n_o = 1;
    end endgenerate

    assign irq_o = s_axi_aresetn && pending;
    // The async path has only assertion authority. Deassertion additionally
    // requires the state machine to release its synchronized fault latch.
    assign inhibit_o = !s_axi_aresetn || fast_fault_i || current_fault || invalidate_i ||
        inhibit_latched || !armed_o;

    initial begin
        if (ADDR_WIDTH < 8 || FRAME_CYCLES < 8 || DEADLINE_GUARD_CYCLES < 1 ||
            DEADLINE_GUARD_CYCLES >= FRAME_CYCLES-2 || WATCHDOG_CYCLES <= FRAME_CYCLES)
            $fatal(1, "AX04B realtime parameters do not leave a valid frame window");
    end

    // Gate off even for a pulse shorter than one fabric period. Deassertion
    // passes through the two ASYNC_REG stages before software can clear.
    always @(posedge s_axi_aclk or posedge fast_fault_i) begin
        if (fast_fault_i) begin
            fault_meta <= 1;
            fault_sync <= 1;
        end else if (!s_axi_aresetn) begin
            fault_meta <= 0;
            fault_sync <= 0;
        end else begin
            fault_meta <= 0;
            fault_sync <= fault_meta;
        end
    end

    always @(posedge s_axi_aclk) begin
        if (!s_axi_aresetn) begin
            aw_seen <= 0;
            w_seen <= 0;
            awaddr <= 0;
            wdata <= 0;
            wstrb <= 0;
            addr_control_q <= 0;
            addr_io_q <= 0;
            data_stop_q <= 0;
            data_zero_q <= 0;
            s_axi_bvalid <= 0;
            s_axi_bresp <= OKAY;
            s_axi_rvalid <= 0;
            s_axi_rresp <= OKAY;
            s_axi_rdata <= 0;
        end else begin
            if (s_axi_awready && s_axi_awvalid) begin
                aw_seen <= 1;
                awaddr <= s_axi_awaddr;
                addr_control_q <= s_axi_awaddr == CONTROL;
                addr_io_q <= s_axi_awaddr == IO_CTRL;
            end
            if (s_axi_wready && s_axi_wvalid) begin
                w_seen <= 1;
                wdata <= s_axi_wdata;
                wstrb <= s_axi_wstrb;
                data_stop_q <= (&s_axi_wstrb) && (s_axi_wdata == STOP || (MBDL4 && s_axi_wdata == 8));
                data_zero_q <= (&s_axi_wstrb) && s_axi_wdata == 0;
            end
            if (s_axi_bvalid && s_axi_bready) s_axi_bvalid <= 0;
            if (write_fire) begin
                aw_seen <= 0;
                w_seen <= 0;
                s_axi_bvalid <= 1;
                s_axi_bresp <= SLVERR;
                if (wstrb == 4'hf && (e3_attempt || ch5_write || permit_write || awaddr == ACK || awaddr == CONTROL || awaddr == COMMIT ||
                    (MBDL4 && awaddr == 'h5c) || awaddr == IO_CTRL || awaddr == SHADOW_TARGET ||
                    (awaddr >= REF_FIRST && awaddr <= REF_LAST && awaddr[1:0] == 0)))
                    s_axi_bresp <= OKAY;
            end
            if (s_axi_rvalid && s_axi_rready) s_axi_rvalid <= 0;
            if (s_axi_arvalid && s_axi_arready) begin
                s_axi_rvalid <= 1;
                s_axi_rresp <= OKAY;
                case (s_axi_araddr)
                    'h00: s_axi_rdata <= E4_ENABLED ? 32'h45345005 :
                        E3_PROFILE != 0 ? 32'h45335000 + E3_PROFILE : MBDL4 ? 32'h41584205 : IDENTITY;
`ifdef MC_IQ
                    'h60: s_axi_rdata <= E4_ENABLED ? E4_HASH : `MC_HASH;
`ifdef E4_CONTROL
                    'h6c: s_axi_rdata <= E4_THRESHOLD;
                    'h70: s_axi_rdata <= {30'd0,trip_reason};
                    'h74: s_axi_rdata <= trip_sample;
                    'h78: s_axi_rdata <= {5'd0,trip_peak};
                    'h7c: s_axi_rdata <= pending ? e4_pending[31:0] : 0;
                    'hc0: s_axi_rdata <= pending ? e4_pending[63:32] : 0;
                    'hc4: s_axi_rdata <= pending ? e4_pending[95:64] : 0;
                    'hc8: s_axi_rdata <= {29'd0, e4_frame_i[97], pending ? e4_pending[97:96] : 2'b00};
                    'hcc: s_axi_rdata <= E4_BUS_GAIN;
                    'hd0: s_axi_rdata <= {28'd0, drive_status_i[0], ch5_permit, ch5_request, ch5_mode};
                    'hd4: s_axi_rdata <= pending ? e4_pending[129:98] : 0;
                    'hdc: s_axi_rdata <= {19'd0, trip_valid, 6'd0, trip_reason==1 ? trip_phase : 2'd0};
                    'he0: s_axi_rdata <= trip_phase==1 ? trip_i[31:0] :
                        trip_phase==2 ? trip_i[63:32] : trip_phase==3 ? trip_i[95:64] : 0;
                    'he4: s_axi_rdata <= trip_i[31:0];
                    'he8: s_axi_rdata <= trip_i[63:32];
                    'hec: s_axi_rdata <= trip_i[95:64];
                    'hf0: s_axi_rdata <= trip_raw[31:0];
                    'hf4: s_axi_rdata <= trip_raw[63:32];
                    'hf8: s_axi_rdata <= trip_raw[95:64];
                    'hfc: s_axi_rdata <= trip_vdc;
`endif
                    'h64: s_axi_rdata <= IQ_LIMIT_Q24;
                    'h68: s_axi_rdata <= ID_LIMIT_Q24;
`endif
                    'h5c: if (MBDL4) s_axi_rdata <= mechanical_zero_o;
                          else begin s_axi_rdata <= 0; s_axi_rresp <= SLVERR; end
                    'h58: if (E3_PROFILE != 0) s_axi_rdata <= {20'd0,e3_reason,e3_status};
                          else if (MBDL4) s_axi_rdata <= {24'd0,drive_status_i};
                          else begin s_axi_rdata <= 0; s_axi_rresp <= SLVERR; end
                    'h04: s_axi_rdata <= AN706_PROFILE ? 32'd3 : (SELFTEST ? 32'd1 : 32'd2);
                    'h08: s_axi_rdata <= 32'd1000;
                    'h0c: s_axi_rdata <= {22'd0, applied_seen, accepted_seen,
                        current_fault || invalidate_i, frame_seen, overrun, active_valid_o,
                        queued, armed_o, inhibit_latched, pending};
                    'h10: s_axi_rdata <= pending_seq;
                    'h14: s_axi_rdata <= overrun_count;
                    'h18: s_axi_rdata <= accepted_version;
                    'h1c: s_axi_rdata <= accepted_target;
                    'h20: s_axi_rdata <= applied_version;
                    'h24: s_axi_rdata <= active_target_o;
                    'h28: s_axi_rdata <= {29'd0, commit_result};
                    'h2c: s_axi_rdata <= p0_id;
                    'h54: s_axi_rdata <= {{(32-P0_AGE_WIDTH){1'b0}},p0_age};
                    IO_CTRL: s_axi_rdata <= {31'd0, ctrl_requested};
                    default: begin
                        s_axi_rdata <= 0;
                        if (s_axi_araddr >= FRAME_FIRST && s_axi_araddr <= FRAME_LAST && s_axi_araddr[1:0] == 0) begin
                            if (pending)
                                s_axi_rdata <= pending_frame[((s_axi_araddr-FRAME_FIRST)>>2)*32 +: 32];
                        end else s_axi_rresp <= SLVERR;
                    end
                endcase
            end
        end
    end

    always @(posedge s_axi_aclk) begin
        if (!s_axi_aresetn) begin
            pending_frame <= 0;
            pending_seq <= SEQ_RESET;
            event_seq <= SEQ_RESET;
            overrun_count <= 0;
            pending <= 0;
            overrun <= 0;
            frame_seen <= 0;
            last_observed_frame <= 0;
            shadow_ref <= 0;
            shadow_target <= 0;
            shadow_written <= 0;
            queued_ref <= 0;
            queued_target <= 0;
            queued <= 0;
            accepted_seen <= 0;
            accepted_version <= 0;
            accepted_target <= 0;
            applied_seen <= 0;
            applied_version <= 0;
            commit_result <= 0;
            active_target_o <= 0;
            mechanical_zero_o <= 0;
            active_reference_o <= 0;
            active_valid_o <= 0;
            p0_seen <= 0;
            p0_id <= 0;
            p0_age <= FRAME_LIMIT;
            ref_age <= REF_LIMIT;
            inhibit_latched <= 1;
            armed_o <= 0;
            ctrl_requested <= 0;
            qualified_since_revoke <= 0;
        end else begin
            if (new_event)
                qualified_since_revoke <= qualified(frame_data_i[191:160], frame_data_i[287:256]);
            if (p0_i || cancel_all || current_fault || fast_fault_i || (watchdog && !accept_commit))
                qualified_since_revoke <= 0;
            // ACK and a new publication are legal in the same cycle. A stale
            // ACK is a no-op, including a stale ACK concurrent with a publish.
            if (exact_ack) pending <= 0;
            if (new_event) begin
                frame_seen <= 1;
                last_observed_frame <= frame_data_i;
                event_seq <= event_seq + 1'b1;
                if (!pending || exact_ack) begin
                    pending_frame <= frame_data_i;
                    pending_seq <= event_seq + 1'b1;
                    pending <= 1;
                end else begin
                    overrun <= 1;
                    overrun_count <= overrun_count + 1'b1;
                end
            end

            if (write_fire && awaddr >= REF_FIRST && awaddr <= REF_LAST && awaddr[1:0] == 0) begin
                if (word_write) shadow_ref[((awaddr-REF_FIRST)>>2)*32 +: 32] <= wdata;
                shadow_written[(awaddr-REF_FIRST)>>2] <= word_write;
            end
            if (write_fire && awaddr == SHADOW_TARGET) begin
                if (word_write) shadow_target <= wdata;
                shadow_written[8] <= word_write;
            end
            // Every attempt consumes the mask. A retry must rewrite every word.
            if (write_fire && awaddr == COMMIT) begin
                shadow_written <= 0;
                if (!commit_shape_ok) commit_result <= INCOMPLETE;
                else if (!target_ok) commit_result <= LATE;
                else if (queued) commit_result <= BUSY;
                else if (!recent_version) commit_result <= OLD_VERSION;
                else if (!accept_commit) commit_result <= SAFETY;
                else commit_result <= ACCEPT;
            end
            if (accept_commit) begin
                queued_ref <= shadow_ref;
                queued_target <= shadow_target;
                queued <= 1;
                accepted_seen <= 1;
                accepted_version <= ref_version;
                accepted_target <= shadow_target;
                ref_age <= 0;
            end else if (ref_age < REF_LIMIT) ref_age <= ref_age + 1'b1;

            if (p0_i) begin
                p0_seen <= 1;
                p0_id <= p0_sample_id_i;
                p0_age <= 0;
                queued <= 0;
                active_valid_o <= queued_for_p0;
                if (queued_for_p0 && !cancel_all) begin
                    active_reference_o <= queued_ref;
                    applied_seen <= 1;
                    applied_version <= queued_ref[255:224];
                    active_target_o <= queued_target;
                end else active_reference_o <= 0;
            end else if (p0_age < FRAME_LIMIT) p0_age <= p0_age + 1'b1;

            if (word_write && awaddr == IO_CTRL && wdata[31:1] == 0)
                ctrl_requested <= wdata[0];
            // Legacy PAUSE keeps QEP powered. E4 uses explicit references
            // for controlled exits. Even a stale legacy write revokes all.
            if (stop_write && (E4_ENABLED || !MBDL4 || wdata != 8)) ctrl_requested <= 0;
            if (MBDL4 && word_write && awaddr == 'h5c && inhibit_latched &&
                !calibration_blocked_o && ctrl_enable_o) mechanical_zero_o <= wdata;
            if (E3_PROFILE == 0 && word_write && awaddr == CONTROL && wdata == CLEAR && may_clear) begin
                inhibit_latched <= 0;
                overrun <= 0;
                armed_o <= 0;
            end
            if (E3_PROFILE == 0 && word_write && awaddr == CONTROL && wdata == ARM && may_clear && !inhibit_latched && !watchdog)
                armed_o <= 1;

            if (cancel_all || current_fault || (invalid_feedback && armed_o) || (watchdog && !accept_commit)) begin
                inhibit_latched <= 1;
                armed_o <= 0;
                if (E4_ENABLED && armed_o) ctrl_requested <= 0;
            end
            if (cancel_all || (watchdog && !accept_commit)) begin
                queued <= 0;
                active_valid_o <= 0;
                active_reference_o <= 0;
            end else if (hazard_blocked) begin
                if (queued && hazardous(queued_ref[223:192])) queued <= 0;
                if (active_valid_o && hazardous(active_reference_o[223:192]) && !p0_i) begin
                    active_valid_o <= 0;
                    active_reference_o <= 0;
                end
            end
            // AN706 超时入口丢弃旧暂存，超时保持期间允许完整重写安全参考以恢复握手。
            if (cancel_all || (AN706_PROFILE ? (watchdog_entry && !accept_commit) : (watchdog && !accept_commit)))
                shadow_written <= 0;
        end
    end
endmodule
