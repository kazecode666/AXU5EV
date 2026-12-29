`timescale 1ns/1ps
// 模块名称：ax03c_an706_observer
// 功能说明：AN706 板级采集、同帧换算、QEP 会合、PS 反馈及内部 FOC 调度。
// 时钟复位：50 MHz AXI/控制同域，低有效同步复位。
// 接口说明：P0、固定 IRQ、参考和 PWM 邮箱复用 AX-04B；AN706 标定为独立 AW/W 接口。
// 数据流与延迟：P0 锁存 ID/tick/QEP；三拍换算后先收专用寄存银行，P300 发布，P334 会合。
// CDC 说明：采集器内同步 BUSY；QEP 独立同步；PWM 通过现有相关时钟邮箱；外部故障异步置禁止。
// 时序设计：原码、换算和会合分级；撤销禁止使用独立快速路径。
// 边界说明：槽 ID 模 2^32 加 500；缺帧、过期、标定变更和故障均禁止报价。
`default_nettype none
module ax03c_an706_observer #(
    parameter integer T11_PREVIEW = 0,
    parameter integer MBDL4 = 0,
    parameter integer ADC_POWER_WAIT_CYCLES = 1_500_000,
    parameter integer CAL_WINDOW_FRAMES = 2048,
    parameter [31:0] SAMPLE_ID_INITIAL = 32'd500,
    parameter [31:0] ENCODER_INITIAL_COUNT = 32'd0,
    parameter bit ENCODER_REVERSE = 1'b0
) (
    (* X_INTERFACE_INFO = "xilinx.com:signal:clock:1.0 s_axi_aclk CLK",
       X_INTERFACE_PARAMETER = "XIL_INTERFACENAME s_axi_aclk, ASSOCIATED_BUSIF s_axi, ASSOCIATED_RESET s_axi_aresetn, FREQ_HZ 49999500" *)
    input wire s_axi_aclk,
    (* X_INTERFACE_INFO = "xilinx.com:signal:reset:1.0 s_axi_aresetn RST",
       X_INTERFACE_PARAMETER = "XIL_INTERFACENAME s_axi_aresetn, POLARITY ACTIVE_LOW" *)
    input wire s_axi_aresetn,
    input wire [15:0] adc_db_i,
    input wire adc_busy_i, adc_first_i,
    output wire adc_convst_o, adc_reset_o, adc_cs_n_o, adc_rd_n_o,
    output wire [2:0] adc_os_o,
    input wire abz_a_i, abz_b_i, abz_z_i,
    input wire ax04b_ps_revoke_i, ax04b_calibration_blocked_i,
    output wire [63:0] debug_o,
    // Module-reference discovery does not read fileset defines for the port
    // list. Production profiles leave these constant-zero ports unconnected.
    output wire [23:0] qep_debug_state_o,
    output wire [31:0] qep_debug_count_o,
    output wire [31:0] qep_debug_illegal_o,
    output wire [127:0] qep_debug_frame_o,
    output reg pwm_anchor_o,
    output wire auto_valid_o,
    output wire [38:0] auto_compare_o,
    output wire [31:0] auto_seq_o,
    output wire auto_inhibit_o,
    input wire auto_ready_i, auto_online_i,
    input wire [31:0] auto_applied_seq_i,
    input wire ax04b_locked_i, ax04b_erri_n_i, ax04b_erru_n_i,
    input wire ax04b_ctrl_enable_i, ax04b_ref_valid_i, ax04b_inhibit_i,
    input wire [255:0] ax04b_reference_i,
    output wire ax04b_p0_o, ax04b_frame_o, ax04b_fault_o, ax04b_invalidate_o,
    output wire [31:0] ax04b_p0_id_o,
    output wire [287:0] ax04b_frame_data_o,
    output wire [322:0] e4_frame_o,
    input wire ch5_relay_i,
    output wire ax04b_pwm_stop_o, ax04b_pwm_enable_o, ax04b_ctrl_enable_o,
    output wire [7:0] drive_status_o,
    input wire [31:0] mechanical_zero_i,
    output wire ax04b_relcon_o, ax04b_encon_o, ax04b_f_reset_n_o,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi AWADDR",
       X_INTERFACE_PARAMETER = "XIL_INTERFACENAME s_axi, PROTOCOL AXI4LITE, DATA_WIDTH 32, ADDR_WIDTH 12, READ_WRITE_MODE READ_WRITE, FREQ_HZ 49999500" *)
    input wire [11:0] s_axi_awaddr,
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
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi ARADDR" *) input wire [11:0] s_axi_araddr,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi ARPROT" *) input wire [2:0] s_axi_arprot,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi ARVALID" *) input wire s_axi_arvalid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi ARREADY" *) output wire s_axi_arready,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi RDATA" *) output wire [31:0] s_axi_rdata,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi RRESP" *) output wire [1:0] s_axi_rresp,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi RVALID" *) output wire s_axi_rvalid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi RREADY" *) input wire s_axi_rready
);
    localparam [12:0] FRAME_LAST = 13'd4999;
    // 现有 PWM 时间基在 P0 前两拍收到锚点，P0 为峰值，P2500 为采用谷值。
    localparam [12:0] PWM_ANCHOR = 13'd4998;
    localparam [12:0] IRQ_PHASE = 13'd300, JOIN_PHASE = 13'd334;
    localparam integer FREEZE_PHASE = 351;
    localparam [31:0] SAMPLE_STEP = 32'd500;
    localparam integer CAL_AGE_WIDTH = $clog2(CAL_WINDOW_FRAMES+1);
    import AX03C_AN706_AN706_Preprocess_pkg::*;

    // P0 冻结位置、tick 和逻辑帧号，物理 CONVST 单独计数。
    reg [12:0] phase;
    reg [63:0] tick, slot_tick;
    reg [31:0] next_id, slot_id, slot_count, slot_illegal, previous_illegal;
    reg slot_qep_ready, slot_z_seen;
    reg [31:0] slot_z_count;
    reg [63:0] slot_z_tick;
    wire [31:0] qep_count, qep_illegal, qep_z_count;
    wire [63:0] qep_z_tick;
    wire qep_ready, qep_z_seen;
    assign ax04b_p0_o = s_axi_aresetn && phase == 0;
    assign ax04b_p0_id_o = next_id;
    assign ax04b_frame_o = s_axi_aresetn && phase == IRQ_PHASE;

    if (1) begin: encoder
        ax03b1_abz_receiver #(.FILTER_CYCLES(2), .INITIAL_COUNT(ENCODER_INITIAL_COUNT)) receiver (
            .clk(s_axi_aclk), .rst(!s_axi_aresetn), .tick(tick),
            .a_async(abz_a_i), .b_async(abz_b_i), .z_async(abz_z_i),
            .q_count(qep_count), .ab_ready(qep_ready), .illegal_count(qep_illegal),
            .z_seen(qep_z_seen), .z_count(qep_z_count), .z_tick(qep_z_tick));
    end
    // 在转换发起的同一拍锁存时间和编码器状态。
    always @(posedge s_axi_aclk) begin
        if (!s_axi_aresetn) begin
            phase <= 0;
            tick <= 0;
            next_id <= SAMPLE_ID_INITIAL;
            slot_id <= 0;
            slot_tick <= 0;
            slot_count <= 0;
            slot_illegal <= 0;
            previous_illegal <= 0;
            slot_qep_ready <= 0;
            slot_z_seen <= 0;
            slot_z_count <= 0;
            slot_z_tick <= 0;
            pwm_anchor_o <= 0;
        end else begin
            tick <= tick + 1'b1;
            phase <= phase == FRAME_LAST ? 13'd0 : phase + 1'b1;
            pwm_anchor_o <= phase == PWM_ANCHOR;
            if (ax04b_p0_o) begin
                next_id <= next_id + SAMPLE_STEP;
                slot_id <= next_id;
                slot_tick <= tick;
                slot_count <= qep_count;
                slot_illegal <= qep_illegal;
                previous_illegal <= slot_illegal;
                slot_qep_ready <= qep_ready;
                slot_z_seen <= qep_z_seen;
                slot_z_count <= qep_z_count;
                slot_z_tick <= qep_z_tick;
            end
        end
    end

    // 故障直接撤销 PWM，解除经过同步。CTRL_EN 仅供无功率反馈缓冲。
    (* ASYNC_REG = "TRUE" *) reg [1:0] fault_release;
    wire fault_assert = !s_axi_aresetn || !ax04b_locked_i ||
        !ax04b_ctrl_enable_i || !ax04b_erri_n_i || !ax04b_erru_n_i;
    // 异步故障可立即置禁止，两个同域时钟后才解除。
    always @(posedge s_axi_aclk or posedge fault_assert)
        if (fault_assert) fault_release <= 0;
        else fault_release <= {fault_release[0], 1'b1};
    assign ax04b_fault_o = !fault_release[1];
    assign ax04b_ctrl_enable_o = s_axi_aresetn && ax04b_locked_i && ax04b_ctrl_enable_i;
    // Reset is independent of fault clear. Only a stopped controller can
    // request one low pulse. The rising edge does not arm or clear the PL.
    reg cal_permit;
    wire cal_busy, cal_done, cal_failed, config_rejected;
    reg [12:0] reset_left;
    reg reset_toggle;
`ifdef E4_CONTROL
    localparam signed [31:0] BUS_GAIN = `E4_U_Q24;
    localparam [31:0] CURRENT_LIMIT = `E4_I_TRIP_Q24;
    localparam bit E4_ENABLED = 1;
    localparam bit POWER_BUILD = CURRENT_LIMIT > 21810381 && CURRENT_LIMIT <= 32'd33554432;
`else
    localparam signed [31:0] BUS_GAIN = 0;
    localparam [31:0] CURRENT_LIMIT = 0;
    localparam bit E4_ENABLED = 0;
    localparam bit POWER_BUILD = 1;
`endif
    // One bounded F_Reset per buffer session. A steady latched low is
    // expected here only, never accepted as permission for the power path.
    reg reset_spent;
    reg [2:0] previous_fault;
    reg [1:0] fault_history;
    wire reset_feedback_ok;
    wire resetting = MBDL4 && reset_left != 0;
    wire reset_allowed = MBDL4 && ax04b_ctrl_enable_o && !resetting &&
        (!E4_ENABLED || (!reset_spent && reset_feedback_ok && previous_fault == 3'b101)) &&
        !ax04b_calibration_blocked_i && ax04b_inhibit_i && !ax04b_ps_revoke_i;
    assign ax04b_f_reset_n_o = !resetting || !ax04b_ctrl_enable_o || ax04b_ps_revoke_i;

    (* ASYNC_REG = "TRUE" *) reg [1:0] erri_diag_sync, erru_diag_sync, fault_diag_ready;
    // 分路诊断同步采样。快速禁止仍直接使用原引脚；短脉冲可以只触发聚合禁止。
    always @(posedge s_axi_aclk) begin
        if (!s_axi_aresetn) begin
            erri_diag_sync <= 0;
            erru_diag_sync <= 0;
            fault_diag_ready <= 0;
        end else begin
            erri_diag_sync <= {erri_diag_sync[0], ax04b_erri_n_i};
            erru_diag_sync <= {erru_diag_sync[0], ax04b_erru_n_i};
            fault_diag_ready <= {fault_diag_ready[0], ax04b_locked_i && ax04b_ctrl_enable_i};
        end
    end

    wire raw_strobe, raw_valid;
    wire [2:0] raw_error;
    wire [31:0] raw_id, convst_count;
    wire [63:0] raw_tick;
    wire [127:0] raw_words;
    an706_capture #(.POWER_WAIT_CYCLES(ADC_POWER_WAIT_CYCLES)) capture (
        .clk_i(s_axi_aclk), .reset_i(!s_axi_aresetn), .sample_i(ax04b_p0_o),
        .sample_id_i(next_id), .sample_tick_i(tick), .adc_busy_i(adc_busy_i),
        .adc_first_i(adc_first_i), .adc_db_i(adc_db_i), .adc_convst_o(adc_convst_o),
        .adc_reset_o(adc_reset_o), .adc_cs_n_o(adc_cs_n_o), .adc_rd_n_o(adc_rd_n_o),
        .adc_os_o(adc_os_o), .frame_strobe_o(raw_strobe), .frame_valid_o(raw_valid),
        .frame_error_o(raw_error), .frame_id_o(raw_id), .frame_tick_o(raw_tick),
        .frame_words_o(raw_words), .convst_count_o(convst_count),
        .timeout_count_o(), .read_error_count_o(), .skipped_count_o());

    // AXI 写通道独立暂存地址和数据。只有命令写才原子提交五路系数或变更资格。
    reg aw_seen, w_seen;
    reg [11:0] awaddr_q;
    reg [31:0] wdata_q, config_version_q;
    reg [3:0] wstrb_q;
    vector_of_signed_logic_32 bias_seed [0:4], gain_seed [0:4];
    reg [4:0] enable_seed;
    reg bus_apply, config_apply, cal_start, cal_abort, cal_clear;
    assign s_axi_awready = s_axi_aresetn && !aw_seen && !s_axi_bvalid;
    assign s_axi_wready = s_axi_aresetn && !w_seen && !s_axi_bvalid;
    // 地址和数据均到齐才应答，暂存写与生效命令独立。
    always @(posedge s_axi_aclk) begin
        if (!s_axi_aresetn) begin
            aw_seen <= 0;
            w_seen <= 0;
            awaddr_q <= 0;
            wdata_q <= 0;
            wstrb_q <= 0;
            s_axi_bvalid <= 0;
            s_axi_bresp <= 0;
            reset_left <= 0;
            reset_toggle <= 0;
            reset_spent <= 0;
            config_version_q <= 0;
            enable_seed <= 0;
            for (int k=0; k<5; k++) begin
                bias_seed[k] <= 0;
                gain_seed[k] <= 0;
            end
            bus_apply <= 0;
            config_apply <= 0;
            cal_start <= 0;
            cal_abort <= 0;
            cal_clear <= 0;
        end else begin
            bus_apply <= 0;
            config_apply <= 0;
            cal_start <= 0;
            cal_abort <= 0;
            cal_clear <= 0;
            if (!ax04b_ctrl_enable_o) reset_spent <= 0;
            if (!ax04b_ctrl_enable_o || ax04b_ps_revoke_i) reset_left <= 0;
            else if (resetting) reset_left <= reset_left - 1'b1;
            if (s_axi_awvalid && s_axi_awready) begin
                aw_seen <= 1;
                awaddr_q <= s_axi_awaddr;
            end
            if (s_axi_wvalid && s_axi_wready) begin
                w_seen <= 1;
                wdata_q <= s_axi_wdata;
                wstrb_q <= s_axi_wstrb;
            end
            if (s_axi_bvalid && s_axi_bready) s_axi_bvalid <= 0;
            if (aw_seen && w_seen && !s_axi_bvalid) begin
                aw_seen <= 0;
                w_seen <= 0;
                s_axi_bvalid <= 1;
                s_axi_bresp <= 2;
                if (wstrb_q == 4'hf && awaddr_q[1:0] == 0) begin
                    if (awaddr_q >= 12'h100 && awaddr_q <= 12'h110) begin
                        bias_seed[(awaddr_q-12'h100)>>2] <= wdata_q;
                        s_axi_bresp <= 0;
                    end else if (awaddr_q >= 12'h114 && awaddr_q <= 12'h124) begin
                        gain_seed[(awaddr_q-12'h114)>>2] <= wdata_q;
                        s_axi_bresp <= 0;
                    // 其余地址按互斥的整字寄存器译码。
                    end else case (awaddr_q)
                        12'h134: if (MBDL4 && wdata_q==32'h46525354) begin
                            s_axi_bresp <= 0;
                            if (reset_allowed && !cal_busy && !cal_permit) begin
                                reset_left <= 13'd5000;
                                reset_toggle <= !reset_toggle;
                                reset_spent <= 1;
                            end
                        end
                        12'h128: if (wdata_q[31:5]==0) begin
                            enable_seed <= wdata_q[4:0];
                            s_axi_bresp <= 0;
                        end
                        12'h12c: begin
                            config_version_q <= wdata_q;
                            s_axi_bresp <= 0;
                        end
                        12'h130: if (E4_ENABLED && wdata_q==16) begin
                            bus_apply <= 1;
                            s_axi_bresp <= 0;
                        end else if (wdata_q==1 || wdata_q==2 || wdata_q==4 || wdata_q==8) begin
                            {cal_clear,cal_abort,cal_start,config_apply} <= wdata_q[3:0];
                            s_axi_bresp <= 0;
                        end
                        default: ;
                    endcase
                end
            end
        end
    end

    wire [15:0] cal_count;
    reg [CAL_AGE_WIDTH-1:0] cal_slots;
    reg cal_timed_out, cal_start_denied;
    reg config_rejected_seen, cal_failed_seen, cal_done_seen;
    reg [4:0] active_enable, apply_enable;
    reg apply_result_due;
    reg [31:0] bus_version;
    reg signed [31:0] bus_bias, bus_gain;
    // 0x130=16 never pulses the five-channel APPLY or the calibration port.
    wire bus_accept = bus_apply && cal_done_seen && !cal_busy && !cal_permit &&
        !apply_result_due && !resetting && ax04b_ctrl_enable_o && ax04b_inhibit_i &&
        !ax04b_calibration_blocked_i && !ax04b_ps_revoke_i && !ax04b_fault_o &&
        enable_seed[3:0] == active_enable[3:0] && &active_enable[2:0] &&
        config_version_q != 0 && config_version_q != bus_version &&
        (!enable_seed[4] || (BUS_GAIN > 0 && $signed(gain_seed[4]) > 0));
    // START 是显式零流确认。无功率配置允许驱动故障或关闭反馈缓冲时采样。
    wire cal_begin = cal_start && !cal_permit && !cal_busy &&
        !ax04b_calibration_blocked_i && !ax04b_ps_revoke_i;
    // Each full APPLY toggles the tag, even if the generated core rejects it.
    // The IRQ freezes the tag alongside the result bits. Only a disarmed,
    // idle transaction can retire the previous calibration result.
    reg config_tag;
    wire retire_result = E4_ENABLED && (cal_clear || config_apply) &&
        !cal_permit && !cal_busy && ax04b_inhibit_i && !ax04b_calibration_blocked_i &&
        !ax04b_ps_revoke_i;
    wire cal_timeout = cal_permit && ax04b_p0_o && cal_slots == CAL_WINDOW_FRAMES-1;
    wire cal_cancel = cal_abort || cal_timeout ||
        (cal_permit && (ax04b_ps_revoke_i || ax04b_calibration_blocked_i));
    // 以 P0 槽计时，坏帧仍消耗预算。PS 撤销或危险参考收回零流许可。
    always @(posedge s_axi_aclk) begin
        if (!s_axi_aresetn) begin
            cal_permit <= 0;
            config_tag <= 0;
            cal_slots <= 0;
            cal_timed_out <= 0;
            cal_start_denied <= 0;
            config_rejected_seen <= 0;
            cal_failed_seen <= 0;
            cal_done_seen <= 0;
        end else begin
            // 生成核的单拍回执可能早于谷值快照。保留到相应的下一次显式命令。
            if (config_apply) config_tag <= !config_tag;
            if (retire_result) begin
                cal_timed_out <= 0;
                cal_start_denied <= 0;
                cal_failed_seen <= 0;
            end
            if (retire_result || (!E4_ENABLED && (config_apply || cal_clear))) config_rejected_seen <= 0;
            if (bus_apply) config_rejected_seen <= !bus_accept;
            if (config_rejected) config_rejected_seen <= 1;
            if (cal_begin || cal_clear) begin
                if (!E4_ENABLED || cal_begin) cal_failed_seen <= 0;
                cal_done_seen <= 0;
            end
            if (cal_failed) cal_failed_seen <= 1;
            if (cal_done) cal_done_seen <= 1;
            if (MBDL4 && (config_apply || cal_failed || cal_cancel || cal_clear))
                cal_done_seen <= 0;
            if (cal_start) cal_start_denied <= !cal_begin;
            if (cal_begin) begin
                cal_permit <= 1;
                cal_slots <= 0;
                cal_timed_out <= 0;
            end else if (cal_permit && ax04b_p0_o && !cal_timeout) cal_slots <= cal_slots + 1'b1;
            if (cal_cancel || cal_clear || config_apply || cal_done || cal_failed)
                cal_permit <= 0;
            if (cal_timeout) cal_timed_out <= 1;
        end
    end

    vector_of_signed_logic_16 raw_code [0:4];
    for (genvar k=0; k<5; k++) begin: code_bits
        assign raw_code[k] = $signed(raw_words[16*k+:16]);
    end
    wire vector_of_signed_logic_32 phase_current [0:2];
    wire vector_of_signed_logic_32 active_bias [0:4];
    wire vector_of_unsigned_logic_32 result_version [0:4], active_version [0:4];
    // 生成核仅对已接受的 APPLY 更新配置。保留启用状态，独立于样本资格。
    always @(posedge s_axi_aclk) begin
        if (!s_axi_aresetn) begin
            bus_version <= 0;
            bus_bias <= 0;
            bus_gain <= 0;
            active_enable <= 0;
            apply_enable <= 0;
            apply_result_due <= 0;
        end else begin
            apply_result_due <= config_apply && !cal_cancel && !cal_clear;
            if (config_apply) apply_enable <= E4_ENABLED ? {1'b0,enable_seed[3:0]} : enable_seed;
            if (apply_result_due && !config_rejected) active_enable <= apply_enable;
            if (E4_ENABLED && (config_apply || cal_clear)) begin
                bus_version <= 0;
                bus_bias <= 0;
                bus_gain <= 0;
            end else if (bus_accept) begin
                active_enable[4] <= enable_seed[4];
                bus_bias <= enable_seed[4] ? bias_seed[4] : 0;
                bus_gain <= enable_seed[4] ? gain_seed[4] : 0;
                bus_version <= config_version_q;
            end
            if (cal_done) active_enable[2:0] <= 3'b111;
            if (cal_clear) active_enable <= 0;
        end
    end
    wire [31:0] idc_q24, vdc_q24, foc_voltage, result_id;
    wire [63:0] sum_q24, result_tick;
    wire [2:0] phase_valid;
    wire idc_valid, vdc_valid, foc_valid, result_strobe;
    wire [31:0] common_vdc, common_voltage;
    wire common_valid, common_foc;
    wire vector_of_signed_logic_32 common_bias [0:4];
    wire vector_of_unsigned_logic_32 common_result [0:4], common_version [0:4];
    AX03C_AN706_AN706_Preprocess preprocess (
        .clk(s_axi_aclk), .reset(!s_axi_aresetn), .clk_enable(1'b1), .ce_out(),
        .sample_strobe(raw_strobe), .raw_valid(raw_valid), .raw_code(raw_code),
        .sample_id(raw_id), .sample_tick(raw_tick), .config_apply(config_apply),
        .config_version(config_version_q), .bias_seed_q16(bias_seed),
        .gain_seed_q24(gain_seed), .channel_enable(enable_seed),
        .cal_start(cal_begin), .cal_abort(cal_cancel), .cal_clear(cal_clear),
        .zero_current(cal_begin || cal_permit), .current_q24(phase_current),
        .idc_q24(idc_q24), .vdc_q24(common_vdc), .i_sum_q24(sum_q24),
        .phase_valid(phase_valid), .idc_valid(idc_valid), .vdc_valid(common_valid),
        .foc_valid(common_foc), .foc_vdc_q24(common_voltage), .result_id(result_id),
        .result_tick(result_tick), .result_strobe(result_strobe), .result_version(common_result),
        .active_bias_q16(common_bias), .active_version(common_version), .cal_count(cal_count), .cal_busy(cal_busy),
        .cal_done(cal_done), .config_rejected(config_rejected), .cal_failed(cal_failed));

    reg raw_seen, raw_good, result_seen, measured_foc_good, slot_revoked;
    // Reuse T10 arithmetic, latency, saturation and FOC qualification unchanged.
    // Only lane 5 is consumed from this pipeline. All other inputs are constants.
    for (genvar lane=0; lane<4; lane++) begin : shared_lanes
        assign active_bias[lane] = common_bias[lane];
        assign active_version[lane] = common_version[lane];
        assign result_version[lane] = common_result[lane];
    end
    reg [127:0] measured_raw;
    wire negative_half_code;
    generate if (E4_ENABLED) begin : independent_bus
        wire vector_of_signed_logic_32 biases [0:4], gains [0:4];
        wire vector_of_unsigned_logic_32 versions [0:4], sampled [0:4];
        wire vector_of_signed_logic_64 scaled [0:4];
        wire [4:0] quality;
        wire valid, strobe;
        wire [31:0] id;
        wire [63:0] stamp;
        for (genvar j=0; j<5; j++) begin : coefficients
            assign biases[j] = j == 4 ? bus_bias : 0;
            assign gains[j] = j == 4 ? bus_gain : 0;
            assign versions[j] = j == 4 ? bus_version : 0;
        end
        AX03C_AN706_Scale_Channels scale_bus (
            .clk(s_axi_aclk), .reset(!s_axi_aresetn), .enb(1'b1),
            .sample_strobe(raw_strobe), .raw_valid(raw_valid), .raw_code(raw_code),
            .sample_id(raw_id), .sample_tick(raw_tick), .active_bias_q16(biases),
            .active_gain_q24(gains), .active_enable({active_enable[4],4'b0}),
            .active_version(versions), .rounded_q24(scaled), .quality(quality),
            .result_id(id), .result_tick(stamp), .result_strobe(strobe), .result_version(sampled));
        AX03C_AN706_DC_Bus_Measurements convert_bus (
            .rounded_q24(scaled), .quality(quality), .idc_q24(), .idc_valid(),
            .vdc_q24(vdc_q24), .vdc_valid(valid));
        wire aligned = strobe && id == result_id && stamp == result_tick &&
            sampled[4] == bus_version && active_enable[4];
        assign vdc_valid = valid && aligned;
        // In signed Q16 the high half is floor(bias), even for negative
        // biases. Only a negative residual within half a converter code
        // can be explained by quantisation alone. Never mark it valid.
        wire [15:0] ch5 = measured_raw[79:64];
        assign negative_half_code = aligned && !valid && !quality[4] &&
            bus_version != 0 && bus_gain > 0 && BUS_GAIN > 0 &&
            ch5 != 16'h8000 && ch5 != 16'h7fff && ch5 == bus_bias[31:16] &&
            bus_bias[15:0] != 0 && bus_bias[15:0] <= 16'h8000;
        AX03C_AN706_FOC_Qualification qualify_bus (
            .phase_valid(phase_valid), .vdc_valid(vdc_valid), .vdc_q24(vdc_q24),
            .foc_valid(foc_valid), .foc_vdc_q24(foc_voltage));
        assign active_bias[4] = bus_bias;
        assign active_version[4] = bus_version;
        assign result_version[4] = sampled[4];
    end else begin : legacy_bus
        assign negative_half_code = 0;
        assign vdc_q24 = common_vdc;
        assign vdc_valid = common_valid;
        assign foc_valid = common_foc;
        assign foc_voltage = common_voltage;
        assign active_bias[4] = common_bias[4];
        assign active_version[4] = common_version[4];
        assign result_version[4] = common_result[4];
    end endgenerate

    reg [2:0] slot_adc_error, measured_phase_valid;
    reg measured_idc_valid, measured_vdc_valid, measured_negative;
    reg [159:0] measured_versions;
    reg [31:0] measured_ia, measured_ib, measured_ic, measured_idc, measured_vdc, measured_foc_vdc;
    reg [63:0] measured_sum;
    reg slot_config_changed, slot_phase_cal;
    wire config_change = config_apply || cal_clear || bus_apply;
    wire phase_cal = cal_permit || cal_busy || cal_begin || cal_done;
    wire change_cal = bus_apply || config_apply || cal_start || cal_abort || cal_clear || cal_timeout;
    wire revoke_now = change_cal || ax04b_ps_revoke_i || ax04b_fault_o;
    // 只有 strobe 和匹配的 ID/tick 可登记测量。撤销先于 IRQ、FOC 冻结和 PWM 使用，
    // 即使旧系数已经在三拍流水线内，也不能重新取得当前槽资格。
    always @(posedge s_axi_aclk) begin
        if (!s_axi_aresetn) begin
            raw_seen <= 0;
            raw_good <= 0;
            result_seen <= 0;
            measured_foc_good <= 0;
            slot_revoked <= 0;
            slot_config_changed <= 0;
            slot_phase_cal <= 0;
            slot_adc_error <= 0;
            measured_phase_valid <= 0;
            measured_idc_valid <= 0;
            measured_vdc_valid <= 0;
            measured_negative <= 0;
            measured_raw <= 0;
            measured_versions <= 0;
            measured_ia <= 0;
            measured_ib <= 0;
            measured_ic <= 0;
            measured_idc <= 0;
            measured_vdc <= 0;
            measured_foc_vdc <= 0;
            measured_sum <= 0;
        end else begin
            if (ax04b_p0_o) begin
                raw_seen <= 0;
                result_seen <= 0;
                slot_revoked <= revoke_now || cal_permit || cal_busy;
                slot_config_changed <= config_change;
                slot_phase_cal <= phase_cal;
            end else begin
                if (revoke_now || cal_permit || cal_busy) slot_revoked <= 1;
                if (config_change) slot_config_changed <= 1;
                if (phase_cal) slot_phase_cal <= 1;
                if (phase < IRQ_PHASE && raw_strobe && raw_id==slot_id && raw_tick==slot_tick) begin
                    raw_seen <= 1;
                    raw_good <= raw_valid;
                    slot_adc_error <= raw_error;
                    measured_raw <= raw_words;
                end
                if (phase < IRQ_PHASE && result_strobe && result_id==slot_id && result_tick==slot_tick) begin
                    result_seen <= 1;
                    measured_foc_good <= foc_valid;
                    measured_phase_valid <= phase_valid;
                    measured_idc_valid <= idc_valid;
                    measured_vdc_valid <= vdc_valid;
                    measured_negative <= negative_half_code;
                    measured_foc_vdc <= foc_voltage;
                    {measured_ia,measured_ib,measured_ic} <= {phase_current[0],phase_current[1],phase_current[2]};
                    {measured_idc,measured_vdc,measured_sum} <= {idc_q24,vdc_q24,sum_q24};
                    measured_versions <= {result_version[4],result_version[3],result_version[2],
                                          result_version[1],result_version[0]};
                end
            end
        end
    end
    wire measurement_current = result_seen && raw_seen && raw_good && !slot_config_changed && !config_change;
    wire [2:0] observed_phase_valid = (measurement_current && !slot_phase_cal && !phase_cal) ?
        measured_phase_valid : 3'd0;
    wire frame_good = measurement_current && !slot_revoked && !revoke_now &&
        !phase_cal && measured_foc_good && (!MBDL4 || (cal_done_seen && !resetting)) &&
        slot_qep_ready && slot_illegal==previous_illegal;
    // 方向与本槽原始计数一起发布，R5 的相对位置/限位与生成角使用同一方向。
    wire [31:0] frame_quality = {22'd0, ENCODER_REVERSE, 1'b0, raw_seen && raw_good, 2'd0, 1'b0,
        frame_good,frame_good,frame_good,slot_qep_ready};
    wire fault_diag_valid = (&fault_diag_ready) && ax04b_ctrl_enable_i;
    wire [2:0] live_fault = {ax04b_fault_o,!erru_diag_sync[1],!erri_diag_sync[1]};
    wire coherent_fault = fault_diag_valid && (live_fault[2] == (|live_fault[1:0]));
    assign reset_feedback_ok = &fault_history && coherent_fault && previous_fault == live_fault;
    always @(posedge s_axi_aclk) begin
        if (!s_axi_aresetn || !coherent_fault || ax04b_ps_revoke_i) begin
            previous_fault <= 0;
            fault_history <= 0;
        end else if (ax04b_frame_o) begin
            previous_fault <= live_fault;
            fault_history <= {fault_history[0] && previous_fault == live_fault,1'b1};
        end else if (previous_fault != live_fault) fault_history <= 0;
    end

    // Same sample as FOC. Saturate before narrowing, including INT32_MIN.
    function automatic [26:0] phase_abs(input [31:0] sample);
        reg [31:0] mag;
        begin
            mag = sample[31] ? (~sample + 32'd1) : sample;
            phase_abs = |mag[31:27] ? 27'h7ffffff : mag[26:0];
        end
    endfunction
    wire [26:0] abs_a = phase_abs(measured_ia);
    wire [26:0] abs_b = phase_abs(measured_ib);
    wire [26:0] abs_c = phase_abs(measured_ic);
    wire [26:0] peak_ab = abs_a > abs_b ? abs_a : abs_b;
    wire [26:0] phase_peak = peak_ab > abs_c ? peak_ab : abs_c;
    wire [27:0] current_sample = MBDL4 && (&observed_phase_valid) ?
        {1'b1, phase_peak} : 28'd0;
    // The result register bank is available before P300. Compare all
    // lanes in parallel at the next edge. A missing result trips at P300.
    // The endpoint latches the veto until a new qualified software CLEAR.
    wire current_over = current_sample[27] &&
        (abs_a >= CURRENT_LIMIT || abs_b >= CURRENT_LIMIT || abs_c >= CURRENT_LIMIT);
    wire current_invalid = (result_seen || ax04b_frame_o) && !current_sample[27];
    reg current_trip;
    always @(posedge s_axi_aclk)
        if (!s_axi_aresetn || ax04b_p0_o) current_trip <= 0;
        else if (E4_ENABLED && POWER_BUILD && MBDL4 && cal_done_seen &&
                 (current_over || (ax04b_calibration_blocked_i && current_invalid)))
            current_trip <= 1;

    // Extra E4 words freeze with the original frame. A valid CH5 reading
    // is independent of the generated FOC bus window and precharge evidence.
    wire [31:0] clipped_sum = measured_sum[63:31] == {33{measured_sum[31]}} ?
        measured_sum[31:0] : (measured_sum[63] ? 32'h80000000 : 32'h7fffffff);
    wire near_zero = measurement_current && !slot_revoked && !revoke_now &&
        !slot_phase_cal && !phase_cal && slot_adc_error == 0 && measured_negative;
    assign e4_frame_o = E4_ENABLED ? {raw_seen && raw_good,
        (raw_seen ? measured_raw[95:0] : 96'd0),
        (result_seen ? {measured_ic, measured_ib, measured_ia} : 96'd0),
        bus_gain, config_tag, near_zero, cal_count, current_trip, active_enable,
        config_rejected_seen, cal_start_denied || cal_timed_out || cal_failed_seen,
        ax04b_f_reset_n_o, ax04b_ctrl_enable_o, cal_done_seen, cal_busy || cal_permit,
        measurement_current && measured_vdc_valid, observed_phase_valid,
        (&observed_phase_valid ? clipped_sum : 32'd0),
        (measurement_current && measured_vdc_valid ? measured_vdc : 32'd0)} : 323'd0;
    wire [31:0] frame_fault = {current_sample, fault_diag_valid, ax04b_fault_o,
        fault_diag_valid && !erru_diag_sync[1], fault_diag_valid && !erri_diag_sync[1]};
    assign ax04b_frame_data_o = {frame_fault,
        (measurement_current && E4_ENABLED ? measured_versions[159:128] :
         !E4_ENABLED && result_seen ? measured_versions[31:0] : 32'd0),
        (result_seen ? measured_versions[31:0] : 32'd0), frame_quality,
        slot_illegal,slot_count,slot_tick,slot_id};
    // 会合失败及无效 IRQ 都先寄存，再撤销邮箱，避免相位译码进入异步清除路径。
    reg invalid_slot, invalid_angle;
    wire angle_strobe, angle_valid;
    always @(posedge s_axi_aclk) begin
        if (!s_axi_aresetn) begin
            invalid_slot <= 0;
            invalid_angle <= 0;
        end else begin
            invalid_slot <= ax04b_frame_o && !frame_good;
            invalid_angle <= phase == JOIN_PHASE && !(angle_strobe && angle_valid);
        end
    end
    wire drive_trip;
    assign ax04b_invalidate_o = current_trip || resetting || drive_trip || change_cal || cal_permit || invalid_slot || invalid_angle;
    assign ax04b_pwm_stop_o = current_trip || resetting || fault_assert || ax04b_fault_o || ax04b_inhibit_i ||
        change_cal || cal_permit || invalid_slot;

    // 角度仍由原生成核计算，输入是 P0 的位置。唯一启动相位限定唯一回执。
    wire signed [63:0] encoder_theta, theta, omega;
    wire [31:0] encoder_version;
    wire [15:0] encoder_phase;
    reg signed [63:0] slot_encoder_theta;
    reg [31:0] slot_encoder_version;
    reg [15:0] slot_encoder_phase;
    reg slot_encoder_valid;
    wire [7:0] ref_flags = ax04b_reference_i[199:192];
    wire join_event = phase == JOIN_PHASE;
    AX04_Angle_Encoder_Angle angle_path (
        .clk(s_axi_aclk), .reset(!s_axi_aresetn), .clk_enable(1'b1),
        .sample_strobe(ax04b_frame_o), .count(slot_count), .ready(slot_qep_ready),
        .zero_count(MBDL4 ? mechanical_zero_i : 32'd0), .phase_offset_count(16'd0), .direction(ENCODER_REVERSE), .config_version(32'd0),
        .theta_q32(encoder_theta), .valid(angle_valid), .result_strobe(angle_strobe),
        .version(encoder_version), .phase_count(encoder_phase), .ce_out());
    // 用本槽生成角回执更新诊断。整圈角独立于参考选择及控制偏置。
    always @(posedge s_axi_aclk) begin
        if (!s_axi_aresetn || ax04b_p0_o) begin
            slot_encoder_theta <= 0;
            slot_encoder_version <= 0;
            slot_encoder_phase <= 0;
            slot_encoder_valid <= 0;
        end else if (join_event && angle_strobe) begin
            slot_encoder_theta <= encoder_theta;
            slot_encoder_version <= encoder_version;
            slot_encoder_phase <= encoder_phase;
            slot_encoder_valid <= angle_valid;
        end
    end
    AX04B_Angle_Control_Angle select_angle (
        .encoder_theta_q32(encoder_theta),
        .phase_bias_q32({{24{ax04b_reference_i[167]}},ax04b_reference_i[167:128]}),
        .fixed_theta_q32((E4_ENABLED && ax04b_reference_i[202]) ?
            ax04b_reference_i[191:128] : 64'd0), .fixed_angle(ref_flags[0]),
        .measured_omega_q24({{24{ax04b_reference_i[103]}},ax04b_reference_i[103:64]}),
        .theta_q32(theta), .omega_q24(omega));

    wire [3:0] drive_intent;
    wire control_status;
    wire [1023:0] control_debug;
    wire [127:0] dq_observation;
`ifdef MC_IQ
    wire [63:0] raw_dq;
`endif
    motor_foc_control #(.FREEZE_PHASE(FREEZE_PHASE), .SAME_FRAME_VDC(1)) controller (
        .clk(s_axi_aclk), .rst(!s_axi_aresetn), .sample_event(ax04b_p0_o),
        .sample_id(next_id), .sample_tick(tick), .feedback_event(join_event),
        .feedback_valid(frame_good && angle_strobe && angle_valid), .feedback_id(slot_id),
        .feedback_tick(slot_tick), .ia(measured_ia), .ib(measured_ib), .ic(measured_ic),
        .theta_e(theta[39:0]), .feedback_vdc_q24(measured_foc_vdc),
        .ref_id(ax04b_reference_i[31:0]), .ref_iq(ax04b_reference_i[63:32]),
`ifdef E4_CONTROL
        .ref_voltage(ax04b_reference_i[201]),
`endif
        .ref_omega(omega[39:0]), .ref_vdc(32'd0), .ref_pi_reset(ref_flags[2]),
        .ref_version(ax04b_reference_i[255:224]),
        .ref_arm(ax04b_ref_valid_i && ref_flags[3] && ref_flags[1] && (!(T11_PREVIEW || MBDL4) || drive_intent[2]) && !ax04b_pwm_stop_o),
        .invalidate(ax04b_pwm_stop_o || ax04b_ps_revoke_i),
        .auto_ready(auto_ready_i), .auto_online(auto_online_i), .auto_applied_seq(auto_applied_seq_i),
        .auto_valid(auto_valid_o), .auto_compare(auto_compare_o), .auto_seq(auto_seq_o),
        .auto_inhibit(auto_inhibit_o), .status_strobe(control_status), .debug_o(control_debug)
`ifdef AX05A_FOC_OBSERVATION
        ,.dq_observation(dq_observation)
`ifdef MC_IQ
        ,.raw_dq(raw_dq)
`endif
`endif
    );
`ifndef AX05A_FOC_OBSERVATION
    assign dq_observation = 0;
`endif

    // 独立 schema 保留 80 字读回宽度，不与 AN9238 的诊断含义混用。
    generate if (MBDL4) begin : physical
        // Registered cumulative outputs avoid glitches across stage changes.
        reg [2:0] stage;
        reg ready, trip, producing;
        wire [2:0] request_bits={ref_flags[1],ref_flags[5],ref_flags[4]};
        wire veto=ax04b_pwm_stop_o || ax04b_ps_revoke_i || !ax04b_ref_valid_i ||
            invalid_angle || !cal_done_seen;
        // The AXI endpoint updates flags atomically on P0. Downstream
        // phase 1 is the sole edge allowed to take one requested step down.
        // A terminating reference can persist until software sees adoption.
        wire reverse = E4_ENABLED && ax04b_reference_i[200];
        wire down = reverse && phase==1 &&
            ((stage==7 && request_bits==3) || (stage==3 && request_bits==1) ||
             (stage==1 && request_bits==0));
        wire forward = !reverse && ((stage==0 && request_bits==1) ||
            (stage==1 && request_bits==3) || (stage==3 && request_bits==7));
        wire bad_flags=!ref_flags[3] || ref_flags[6] || (ref_flags[7] && request_bits!=0);
        // ref_arm falls on P0 of an explicit 7->3. That expected inhibit
        // must not drop RELCON. Any missed PWM in the preceding frame has
        // already tripped the P2510 check. No exception for actual vetoes.
        wire lost_pwm=stage==7 && !down && ((producing && auto_inhibit_o) ||
            (phase==2510 && (auto_inhibit_o || auto_applied_seq_i!=slot_id)));
        always @(posedge s_axi_aclk) begin
            if (!s_axi_aresetn || veto || !POWER_BUILD) begin
                stage<=0;
                ready<=0;
                trip<=0;
                producing<=0;
            end else if (request_bits==0 && stage==0) begin
                ready<=!reverse && ref_flags[3] && ref_flags[7] && !ref_flags[6];
            end else if (!ready || bad_flags || lost_pwm ||
                         !(stage==request_bits || forward || down)) begin
                stage<=0;
                ready<=0;
                trip<=1;
                producing<=0;
            end else begin
                stage<=request_bits;
                if (down) begin
                    producing<=0;
                    if (request_bits==0) ready<=0;
                end else if (stage==7 && !auto_inhibit_o) producing<=1;
            end
        end
        assign drive_trip=trip;
        assign drive_intent={1'b0,stage};
        // Only the relay can bypass the formal sequence. The formal
        // inhibit remains asserted through the entire independent session.
        wire relay_only = E4_ENABLED && ch5_relay_i && ax04b_inhibit_i &&
            stage == 0 && ax04b_ctrl_enable_o && cal_done_seen &&
            !fault_assert && !ax04b_fault_o && !current_trip && !resetting &&
            !change_cal && !ax04b_ps_revoke_i;
        assign ax04b_relcon_o=POWER_BUILD && ((stage[0] && !veto) || relay_only);
        assign ax04b_encon_o=POWER_BUILD && stage[1] && !veto;
        assign ax04b_pwm_enable_o=POWER_BUILD && stage[2] && !veto && !auto_inhibit_o;
        assign drive_status_o={reset_toggle,resetting,cal_done_seen,ready && !veto,
            ax04b_pwm_enable_o,stage[2:1] & {2{!veto}},ax04b_relcon_o};
    end else begin : isolated
        assign drive_status_o=0;
        assign drive_trip=0;
        assign ax04b_relcon_o=0;
        assign ax04b_encon_o=0;
        assign ax04b_pwm_enable_o=0;
        if (T11_PREVIEW) begin : preview
        t11_sequence drive(.clk(s_axi_aclk),.rst_n(s_axi_aresetn),
            .stop(ax04b_pwm_stop_o || ax04b_ps_revoke_i),
            // slot_encoder_valid is cleared at every P0. The applied reference
            // already carries previous-frame checks. Invalidate on a missed join.
            .valid_ref(ax04b_ref_valid_i),.frame_ok(!invalid_angle && !invalid_slot),
            .flags(ref_flags),.intent(drive_intent));
        end else assign drive_intent=0;
    end
    endgenerate
`ifdef MC_IQ
    localparam integer DIAG_WORDS = 82;
`else
    localparam integer DIAG_WORDS = 80;
`endif
    reg [32*DIAG_WORDS-1:0] snapshot_payload;
    always @* begin
        snapshot_payload = 0;
        snapshot_payload[0+:32] = 32'h41374331;
        snapshot_payload[1*32+:32] = 2;
        snapshot_payload[2*32+:32] = {13'd0,near_zero,cal_done_seen,cal_start_denied,cal_timed_out,cal_failed_seen,
            config_rejected_seen,cal_busy,slot_revoked, (raw_seen ? slot_adc_error : 3'd0),
            raw_seen,result_seen,&observed_phase_valid,
            measurement_current && measured_vdc_valid,measurement_current && measured_idc_valid,
            observed_phase_valid};
        snapshot_payload[3*32+:32] = slot_id;
        snapshot_payload[4*32+:64] = slot_tick;
        snapshot_payload[6*32+:128] = raw_seen ? measured_raw : 128'd0;
        snapshot_payload[10*32+:32] = result_seen ? measured_ia : 32'd0;
        snapshot_payload[11*32+:32] = result_seen ? measured_ib : 32'd0;
        snapshot_payload[12*32+:32] = result_seen ? measured_ic : 32'd0;
        snapshot_payload[13*32+:32] = result_seen ? measured_idc : 32'd0;
        snapshot_payload[14*32+:32] = result_seen ? measured_vdc : 32'd0;
        snapshot_payload[15*32+:64] = result_seen ? measured_sum : 64'd0;
        snapshot_payload[17*32+:160] = result_seen && (!E4_ENABLED || measurement_current) ? measured_versions : 160'd0;
        snapshot_payload[22*32+:32] = convst_count;
        snapshot_payload[23*32+:32] = {16'd0,cal_count};
        snapshot_payload[24*32+:32] = slot_count;
        snapshot_payload[25*32+:32] = slot_illegal;
        snapshot_payload[26*32+:32] = {4'd0,drive_intent,frame_fault[3:0],active_enable,13'd0,slot_encoder_valid,slot_z_seen};
        snapshot_payload[27*32+:32] = slot_z_count;
        snapshot_payload[28*32+:64] = slot_z_tick;
        snapshot_payload[30*32+:64] = slot_encoder_theta;
        snapshot_payload[32*32+:32] = {16'd0,slot_encoder_phase};
        snapshot_payload[33*32+:32] = slot_encoder_version;
        for (int lane=0; lane<5; lane++)
            snapshot_payload[(34+lane)*32+:32] = active_bias[lane];
        snapshot_payload[39*32+:32] = active_version[0];
        snapshot_payload[40*32+:32] = active_version[1];
        snapshot_payload[41*32+:1024] = control_debug;
        snapshot_payload[73*32+:128] = dq_observation;
        snapshot_payload[77*32+:96] = {active_version[4],active_version[3],active_version[2]};
`ifdef MC_IQ
        snapshot_payload[80*32+:64] = raw_dq;
`endif
    end
`ifdef E4_CONTROL
    e4_history_axi #(.SNAP_WORDS(DIAG_WORDS)) snapshot (
`else
    ax03b1_snapshot_axi #(.SNAP_WORDS(DIAG_WORDS)) snapshot (
`endif
        .clk(s_axi_aclk),.rst_n(s_axi_aresetn),.publish_i(control_status),
        .payload_i(snapshot_payload),.epoch_i(32'h41374301),
        .s_axi_araddr(s_axi_araddr),.s_axi_arvalid(s_axi_arvalid),.s_axi_arready(s_axi_arready),
        .s_axi_rdata(s_axi_rdata),.s_axi_rresp(s_axi_rresp),.s_axi_rvalid(s_axi_rvalid),.s_axi_rready(s_axi_rready));
    assign debug_o = {slot_id,phase,adc_db_i,raw_strobe,result_strobe,frame_good};
endmodule
`default_nettype wire
