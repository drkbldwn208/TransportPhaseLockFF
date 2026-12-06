`timescale 1ns / 1ps
// Triangle at a 960 kHz update rate (245.76 MHz / 256).
// position is normalized to +/-2^30; rate_word is cycles/tick in Q0.32.
// range_word units are frequency codes, or Q16 DAC codes for voltage scanning.
// Frequency scans return to zero when disabled; voltage scans hold instead.
module laser_pll_scan (
    input wire clk, rst_n,
    input wire [31:0] control, range_word, rate_word,
    input wire voltage_mode,
    output wire tick,
    output reg signed [31:0] offset_word,
    output wire moving,
    output wire fault
);
    reg [7:0] divider;
    reg signed [32:0] position;
    reg descending;
    reg signed [32:0] next_position;
    reg next_descending;
    reg signed [56:0] product;
    reg [1:0] update;
    wire center = control[2] || (!control[0] && !voltage_mode);
    wire advance = control[0] && !control[1] && !center;
    wire [31:0] step = rate_word;
    assign fault = range_word[31] || rate_word==0 || rate_word>32'h40000000;
    assign tick = divider==8'hff;
    assign moving = !fault && ((center && position!=0) || advance);
    always @* begin
        next_position=position;
        next_descending=descending;
        if (center) begin
            if (position>0) next_position = position>$signed({1'b0,step}) ? position-$signed({1'b0,step}) : 0;
            else if (position<0) next_position = -position>$signed({1'b0,step}) ? position+$signed({1'b0,step}) : 0;
            if (next_position==0) next_descending=0;
        end else if (advance) begin
            next_position=descending ? position-$signed({1'b0,step}) : position+$signed({1'b0,step});
            if (next_position>33'sd1073741824) begin
                next_position=33'sd2147483648-next_position;
                next_descending=1;
            end else if (next_position < -33'sd1073741824) begin
                next_position=-33'sd2147483648-next_position;
                next_descending=0;
            end
        end
    end
    always @(posedge clk) begin
        if (!rst_n) begin
            divider<=0; position<=0; descending<=0;
            product<=0; offset_word<=0; update<=0;
        end else begin
            divider<=divider+1'b1;
            // An invalid GPIO configuration holds the last output rather than
            // multiplying by a malformed range or completing a pending update.
            update<=fault ? 2'b0 : {update[0],tick};
            if (tick && !fault) begin position<=next_position; descending<=next_descending; end
            // 24-bit normalized coordinate retains sub-DAC-code voltage steps.
            if (tick && !fault) product <= $signed(position[31:8]) * $signed({1'b0,range_word});
            if (update[0] && !fault) offset_word <= product >>> 22;
        end
    end
endmodule
