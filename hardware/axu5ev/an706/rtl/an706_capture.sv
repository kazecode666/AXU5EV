`timescale 1ns/1ps

// 50 MHz AD7606 parallel receiver. sample_i is the shared P0 event.
module an706_capture #(
    parameter int unsigned POWER_WAIT_CYCLES = 1_500_000  // 30 ms
) (
    input  logic         clk_i,
    input  logic         reset_i,       // synchronous to clk_i
    input  logic         sample_i,      // one cycle every 5000 cycles
    input  logic [31:0]  sample_id_i,
    input  logic [63:0]  sample_tick_i,
    input  logic         adc_busy_i,
    input  logic         adc_first_i,
    input  logic [15:0]  adc_db_i,
    output logic         adc_convst_o,
    output logic         adc_reset_o,
    output logic         adc_cs_n_o,
    output logic         adc_rd_n_o,
    output wire  [2:0]   adc_os_o,
    output logic         frame_strobe_o,
    output logic         frame_valid_o,
    output logic [2:0]   frame_error_o,
    output logic [31:0]  frame_id_o,
    output logic [63:0]  frame_tick_o,
    output logic [127:0] frame_words_o,  // CH1 at [15:0], CH8 at [127:112]
    output logic [31:0]  convst_count_o,
    output logic [31:0]  timeout_count_o,
    output logic [31:0]  read_error_count_o,
    output logic [31:0]  skipped_count_o,
    output wire  [21:0]  read_debug_o
);
    localparam logic [2:0] OK = 3'd0, NOT_READY = 3'd1, BUSY_NO_RISE = 3'd2,
                           BUSY_NO_FALL = 3'd3, FIRSTDATA_ERROR = 3'd4,
                           BUSY_DURING_READ = 3'd5;
    localparam int unsigned WAIT_WIDTH = $clog2(POWER_WAIT_CYCLES + 1);
    localparam logic [8:0] BUSY_RISE_LIMIT = 9'd10, BUSY_FALL_LIMIT = 9'd222;
    typedef enum logic [3:0] {
        POWER_WAIT, ADC_RESET, RESET_GUARD, IDLE, WAIT_RISE, WAIT_FALL,
        SELECT_SETUP, READ_LOW, READ_HIGH
    } state_t;

    state_t state_q;
    (* ASYNC_REG = "TRUE", SHREG_EXTRACT = "NO" *)
    logic busy_meta_q, busy_sync_q;
    logic [WAIT_WIDTH-1:0] power_count_q;
    logic [8:0] age_q;
    logic [5:0] delay_q;
    logic [2:0] channel_q;
    logic [31:0] pending_id_q;
    logic [63:0] pending_tick_q;
    logic [127:0] shadow_q;

    // Coherent, RD-timed inputs. Both registers use the same capture enable.
    (* DONT_TOUCH = "TRUE" *) logic [15:0] capture_db_q;
    (* DONT_TOUCH = "TRUE" *) logic capture_first_q;
    logic [2:0] error_now;
    wire reading = state_q == SELECT_SETUP || state_q == READ_LOW || state_q == READ_HIGH;
    wire sample_slot = state_q == IDLE || state_q == POWER_WAIT ||
                       state_q == ADC_RESET || state_q == RESET_GUARD;

    assign adc_os_o = 3'b000;
    // ILA visibility comes from the timed and synchronized receiver registers.
    assign read_debug_o = {busy_sync_q, capture_first_q, channel_q,
                           state_q == READ_LOW && delay_q == 6'd3, capture_db_q};

    always_ff @(posedge clk_i) begin
        // The first synchronizer stage has no fanout other than stage two.
        busy_meta_q <= adc_busy_i;
        busy_sync_q <= busy_meta_q;
        if (state_q == READ_LOW && delay_q == 6'd2) begin
            capture_db_q <= adc_db_i;
            capture_first_q <= adc_first_i;
        end
    end

    always_comb begin
        error_now = OK;
        if (state_q == WAIT_RISE && age_q == BUSY_RISE_LIMIT - 1'b1 && !busy_sync_q)
            error_now = BUSY_NO_RISE;
        else if (state_q == WAIT_FALL && age_q == BUSY_FALL_LIMIT - 1'b1 && busy_sync_q)
            error_now = BUSY_NO_FALL;
        else if (reading && busy_sync_q)
            error_now = BUSY_DURING_READ;
        else if (state_q == READ_HIGH && delay_q == 0 && capture_first_q != (channel_q == 0))
            error_now = FIRSTDATA_ERROR;
    end

    always_ff @(posedge clk_i) begin
        if (reset_i) begin
            state_q <= POWER_WAIT;
            power_count_q <= WAIT_WIDTH'(POWER_WAIT_CYCLES);
            age_q <= '0;
            delay_q <= '0;
            channel_q <= '0;
            pending_id_q <= '0;
            pending_tick_q <= '0;
            shadow_q <= '0;
            adc_reset_o <= 1'b0;
            adc_convst_o <= 1'b0;
            adc_cs_n_o <= 1'b1;
            adc_rd_n_o <= 1'b1;
            frame_strobe_o <= 1'b0;
            frame_valid_o <= 1'b0;
            frame_error_o <= OK;
            frame_id_o <= '0;
            frame_tick_o <= '0;
            frame_words_o <= '0;
            convst_count_o <= '0;
            timeout_count_o <= '0;
            read_error_count_o <= '0;
            skipped_count_o <= '0;
        end else begin
            frame_strobe_o <= 1'b0;
            if (state_q == WAIT_RISE || state_q == WAIT_FALL) begin
                age_q <= age_q + 1'b1;
                if (age_q == 9'd2)
                    adc_convst_o <= 1'b0;   // 60 ns high
            end

            if (error_now != OK) begin
                frame_strobe_o <= 1'b1;
                frame_valid_o <= 1'b0;
                frame_error_o <= error_now;
                frame_id_o <= pending_id_q;
                frame_tick_o <= pending_tick_q;
                frame_words_o <= '0;
                if (error_now == BUSY_NO_RISE || error_now == BUSY_NO_FALL)
                    timeout_count_o <= timeout_count_o + 1'b1;
                else
                    read_error_count_o <= read_error_count_o + 1'b1;
                adc_cs_n_o <= 1'b1;
                adc_rd_n_o <= 1'b1;
                adc_convst_o <= 1'b0;
                adc_reset_o <= 1'b1;
                delay_q <= '0;
                state_q <= ADC_RESET;
            end else begin
                if (sample_i && sample_slot && (state_q != IDLE || busy_sync_q)) begin
                    frame_strobe_o <= 1'b1;
                    frame_valid_o <= 1'b0;
                    frame_error_o <= NOT_READY;
                    frame_id_o <= sample_id_i;
                    frame_tick_o <= sample_tick_i;
                    frame_words_o <= '0;
                    skipped_count_o <= skipped_count_o + 1'b1;
                end
                case (state_q)
                    POWER_WAIT: begin
                        power_count_q <= power_count_q - 1'b1;
                        if (power_count_q == 1) begin
                            adc_reset_o <= 1'b1;
                            delay_q <= '0;
                            state_q <= ADC_RESET;
                        end
                    end
                    ADC_RESET: begin
                        delay_q <= delay_q + 1'b1;
                        if (delay_q == 6'd3) begin
                            adc_reset_o <= 1'b0;   // 80 ns high
                            delay_q <= '0;
                            state_q <= RESET_GUARD;
                        end
                    end
                    RESET_GUARD: begin
                        delay_q <= delay_q + 1'b1;
                        if (delay_q == 6'd49)
                            state_q <= IDLE;      // 1 us after RESET falls
                    end
                    IDLE: begin
                        if (sample_i && !busy_sync_q) begin
                            pending_id_q <= sample_id_i;
                            pending_tick_q <= sample_tick_i;
                            adc_convst_o <= 1'b1;
                            convst_count_o <= convst_count_o + 1'b1;
                            age_q <= '0;
                            state_q <= WAIT_RISE;
                        end
                    end
                    WAIT_RISE: begin
                        if (busy_sync_q)
                            state_q <= WAIT_FALL;
                    end
                    WAIT_FALL: begin
                        if (!busy_sync_q && age_q >= 9'd2) begin
                            adc_cs_n_o <= 1'b0;
                            channel_q <= '0;
                            state_q <= SELECT_SETUP;
                        end
                    end
                    SELECT_SETUP: begin
                        adc_rd_n_o <= 1'b0;       // 20 ns after CS falls
                        delay_q <= '0;
                        state_q <= READ_LOW;
                    end
                    READ_LOW: begin
                        delay_q <= delay_q + 1'b1;
                        if (delay_q == 6'd3) begin
                            adc_rd_n_o <= 1'b1;   // 80 ns low, capture at +60 ns
                            delay_q <= '0;
                            state_q <= READ_HIGH;
                        end
                    end
                    READ_HIGH: begin
                        if (delay_q == 0) begin
                            shadow_q[{channel_q, 4'b0} +: 16] <= capture_db_q;
                            delay_q <= 6'd1;
                        end else if (channel_q == 3'd7) begin
                            adc_cs_n_o <= 1'b1;   // 40 ns after final RD rises
                            frame_strobe_o <= 1'b1;
                            frame_valid_o <= 1'b1;
                            frame_error_o <= OK;
                            frame_id_o <= pending_id_q;
                            frame_tick_o <= pending_tick_q;
                            frame_words_o <= shadow_q;
                            state_q <= IDLE;
                        end else begin
                            channel_q <= channel_q + 1'b1;
                            adc_rd_n_o <= 1'b0;   // 40 ns high
                            delay_q <= '0;
                            state_q <= READ_LOW;
                        end
                    end
                    default: state_q <= IDLE;
                endcase
            end
        end
    end
endmodule
