`timescale 1ns/1ps

module ad7606_model (
    input  logic         convst_i,
    input  logic         reset_i,
    input  logic         cs_n_i,
    input  logic         rd_n_i,
    input  logic [127:0] words_i,
    input  int unsigned  busy_rise_ns_i,
    input  int unsigned  conversion_ns_i,
    input  int unsigned  access_ns_i,
    input  logic         no_busy_i,
    input  logic         no_busy_fall_i,
    input  logic         force_busy_i,
    input  logic         bad_first_i,
    input  logic         interrupt_read_i,
    output wire          busy_o,
    output wire          first_o,
    output wire [15:0]   db_o
);
    logic converting = 0;
    logic [127:0] sampled;
    logic [15:0] db;
    logic first;
    logic read_interrupted = 0;
    int unsigned word_index = 0;
    int unsigned generation = 0;

    assign busy_o = converting || force_busy_i || read_interrupted;
    assign db_o = cs_n_i ? 16'hzzzz : db;
    assign first_o = cs_n_i ? 1'bz : first;

    always @(posedge reset_i) begin
        generation++;
        converting = 0;
    end

    // Abort delayed BUSY events when RESET invalidates the conversion.
    always @(posedge convst_i) begin
        sampled = words_i;
        if (!no_busy_i) fork
            begin
                automatic int unsigned started_generation = generation;
                #(busy_rise_ns_i);
                if (started_generation == generation) converting = 1;
                #(conversion_ns_i);
                if (started_generation == generation && !no_busy_fall_i) converting = 0;
            end
        join_none
    end

    always @(negedge cs_n_i)
        word_index = 0;

    always @(posedge cs_n_i)
        read_interrupted <= 0;

    always @(negedge rd_n_i) begin
        if (!cs_n_i) begin
            db <= #(access_ns_i) sampled[word_index * 16 +: 16];
            first <= #(access_ns_i) (word_index == (bad_first_i ? 1 : 0));
            if (interrupt_read_i && word_index == 3)
                read_interrupted <= #5 1;
            word_index++;
        end
    end
endmodule
