`timescale 1ns/1ps
`ifdef E4_CONTROL
// Read-only E4 observation history. A write is unconditional on every
// publication and has no dependency on AXI progress or control permissions.
// 0x000 BEGIN still freezes the previous latest row as in ax03b1_snapshot_axi.
// 0x800 + (sample_id & 0x7fc) is an indexed BEGIN. +500 per frame advances
// this address by 125 words, relatively prime to 512, even at uint32 wrap.
// Return sequence, epoch, flags and payload exactly as on the original bus.
// Bit 0 of flags is zero for an unwritten row. Readers must match BOTH the
// full sample_id and the 64-bit tick; older rows can have been overwritten.
module e4_history_axi #(parameter integer SNAP_WORDS=82) (
    input wire clk, rst_n, publish_i,
    input wire [SNAP_WORDS*32-1:0] payload_i,
    input wire [31:0] epoch_i,
    input wire [11:0] s_axi_araddr,
    input wire s_axi_arvalid,
    output wire s_axi_arready,
    output reg [31:0] s_axi_rdata,
    output reg [1:0] s_axi_rresp,
    output reg s_axi_rvalid,
    input wire s_axi_rready
);
    localparam integer LAST_ADDR = 12+4*(SNAP_WORDS-1);
    localparam integer WIDTH = 32*SNAP_WORDS+67;
    reg [31:0] latest_seq;
    reg [8:0] latest_index;
    reg [511:0] written;
    reg latest_valid, wrap_seen;
    reg opening, frozen, frozen_valid, retire;
    wire [8:0] write_index = payload_i[3*32+2+:9];
    wire [8:0] read_index = s_axi_araddr[11] ? s_axi_araddr[10:2] : latest_index;
    wire [2:0] next_flags = {wrap_seen || (&latest_seq), !latest_valid, 1'b1};
    wire [31:0] next_seq = latest_seq+1;
    wire begin_read = s_axi_araddr == 0 || (s_axi_araddr[11] && s_axi_araddr[1:0]==0);
    // Never request a BRAM read/write collision. The ordinary latest index
    // always differs from the row now being written.
    assign s_axi_arready = rst_n && !opening && !s_axi_rvalid &&
        !(publish_i && s_axi_araddr[11]);
    wire accept = s_axi_arvalid && s_axi_arready;
    // No reset on BRAM. Reset only the validity bitmap. A BEGIN snapshots the
    // *whole* row into the read registers, safe across a stalled AXI master.
    (* ram_style = "block" *) reg [WIDTH-1:0] history [0:511];
    reg [WIDTH-1:0] row;
    always @(posedge clk) begin
        if (rst_n && publish_i)
            history[write_index] <= {payload_i,epoch_i,next_flags,next_seq};
        if (accept && begin_read && (s_axi_araddr[11] || latest_valid))
            row <= history[read_index];
    end
    wire [SNAP_WORDS*32-1:0] payload = row[WIDTH-1:67];
    always @(posedge clk) begin
        if (!rst_n) begin
            written <= 0;
            latest_valid <= 0;
            latest_index <= 0;
            latest_seq <= 0;
            wrap_seen <= 0;
            opening <= 0;
            frozen <= 0;
            frozen_valid <= 0;
            retire <= 0;
            s_axi_rvalid <= 0;
            s_axi_rdata <= 0;
            s_axi_rresp <= 0;
        end else begin
            if (publish_i) begin
                latest_seq <= next_seq;
                latest_index <= write_index;
                written[write_index] <= 1;
                latest_valid <= 1;
                wrap_seen <= next_flags[2];
            end
            if (s_axi_rvalid && s_axi_rready) begin
                s_axi_rvalid <= 0;
                if (retire) frozen <= 0;
            end
            if (opening) begin
                opening <= 0;
                frozen <= 1;
                s_axi_rvalid <= 1;
                s_axi_rresp <= 0;
                s_axi_rdata <= frozen_valid ? row[31:0] : 0;
            end
            if (accept) begin
                s_axi_rvalid <= 1;
                s_axi_rresp <= 2'b10;
                retire <= 0;
                s_axi_rdata <= 0;
                if (begin_read) begin
                    if (s_axi_araddr[11] || latest_valid) begin
                        opening <= 1;
                        frozen_valid <= written[read_index];
                        s_axi_rvalid <= 0;
                    end
                end else if (frozen && s_axi_araddr[1:0]==0 && s_axi_araddr<=LAST_ADDR) begin
                    s_axi_rresp <= 0;
                    if (s_axi_araddr==LAST_ADDR) retire <= 1;
                    if (frozen_valid) begin
                        if (s_axi_araddr==4) s_axi_rdata <= row[66:35];
                        else if (s_axi_araddr==8) s_axi_rdata <= {29'd0,row[34:32]};
                        else s_axi_rdata <= payload[((s_axi_araddr-12)>>2)*32+:32];
                    end
                end
            end
        end
    end
endmodule
`endif
