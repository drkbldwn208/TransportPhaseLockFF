`timescale 1ns / 1ps
// Frequency word: ADC sample rate / 2^32 Hz per code.
// gain_word = {signed exponent, unsigned Q0.24 mantissa}.
// DAC target = frequency_word * mantissa * 2^(exponent-24).
module laser_pll_frequency_scale (
    input wire clk, rst_n,
    input wire signed [31:0] frequency_word,
    input wire valid,
    input wire [31:0] gain_word,
    input wire invert,
    output reg signed [15:0] dac_code,
    output reg output_valid, saturated
);
    reg signed [56:0] product;
    reg [56:0] magnitude, rounded;
    reg sign1, sign2, sign3;
    reg [5:0] shift1, shift2, shift3;
    reg [2:0] valid_pipe;
    wire signed [7:0] exponent = gain_word[31:24];
    wire gain_good = exponent >= -16 && exponent <= 16;
    wire [56:0] scaled = rounded >> shift3;
    always @(posedge clk) begin
        if (!rst_n) begin
            product<=0; magnitude<=0; rounded<=0;
            sign1<=0; sign2<=0; sign3<=0;
            shift1<=24; shift2<=24; shift3<=24;
            valid_pipe<=0; dac_code<=0; output_valid<=0; saturated<=0;
        end else begin
            product <= frequency_word * $signed({1'b0,gain_word[23:0]});
            sign1 <= invert;
            shift1 <= 24-exponent;
            magnitude <= product[56] ? -product : product;
            sign2 <= product[56] ^ sign1;
            shift2 <= shift1;
            rounded <= magnitude + (57'd1 << (shift2-1'b1));
            sign3 <= sign2;
            shift3 <= shift2;
            valid_pipe <= {valid_pipe[1:0],valid && gain_good};
            output_valid <= valid_pipe[2];
            saturated <= valid_pipe[2] && (sign3 ? scaled>32768 : scaled>32767);
            if (!valid_pipe[2]) dac_code<=0;
            else if (sign3) dac_code <= scaled>32768 ? -16'sd32768 : -$signed(scaled[15:0]);
            else dac_code <= scaled>32767 ? 16'sd32767 : scaled[15:0];
        end
    end
endmodule
