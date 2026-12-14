`timescale 1ns / 1ps

// One pole pair. Every four ADC clocks, u := p*u + b*x.
// Keep real and imaginary state at the same sample time. Three multipliers
// evaluate the real part on phase 0 and the imaginary part on phase 1.
module complex_mode #(
    parameter signed [17:0] POLE_REAL = 0, POLE_IMAG = 0,
    parameter signed [17:0] DRIVE_REAL = 0, DRIVE_IMAG = 0,
    parameter integer DRIVE_SHIFT = 0, POLE_SHIFT = 0
) (
    input wire clk, rst_n,
    input wire imag_products,       // high only on phase 1
    input wire update_real,         // high only on phase 2
    input wire update_imag,         // high only on phase 3
    input wire signed [24:0] input_q9,
    output reg signed [24:0] state_real_q9
);
    localparam signed [44:0] HALF_Q17 = 45'sd65536;
    reg signed [24:0] state_imag_q9;
    wire signed [24:0] cos_state = imag_products ? state_imag_q9 : state_real_q9;
    wire signed [24:0] sin_state = imag_products ? state_real_q9 : state_imag_q9;
    wire signed [17:0] drive_gain = imag_products ? DRIVE_IMAG : DRIVE_REAL;

    reg signed [42:0] cos_product, sin_product, drive_product;
    wire signed [44:0] scaled_drive = drive_product >>> DRIVE_SHIFT;

    // The saved fractional remainder is added on the next correction sample.
    // This preserves weak tones and suppresses the low-frequency rounding
    // noise of narrow, high-Q modes without increasing multiplier widths.
    reg signed [17:0] real_remainder, imag_remainder;
    // Store and multiply p-1. Adding the old state back gives p*u;
    // allocating all coefficient bits to p-1 resolves the narrow damping.
    // Products for real and imaginary state are available on successive clocks.
    // Keeping this intermediate addition registered gives the final round and
    // state update their own cycle. Only the real state enters the output sum.
    // Keep wide adds in FPGA carry chains; reserve the DSPs for multiplication.
    (* use_dsp = "no" *) wire signed [43:0] rotated =
        imag_products ? (cos_product - sin_product) : (cos_product + sin_product);
    (* use_dsp = "no" *) reg signed [44:0] state_increment;
    wire signed [17:0] remainder = update_real ? real_remainder : imag_remainder;
    wire signed [44:0] rounded_increment = state_increment + remainder + HALF_Q17;
    wire signed [17:0] new_remainder =
        $signed({1'b0, rounded_increment[16:0]}) - 18'sd65536;

    always @(posedge clk) begin
        cos_product <= cos_state * POLE_REAL;
        sin_product <= sin_state * POLE_IMAG;
        drive_product <= input_q9 * drive_gain;
        state_increment <= (rotated >>> POLE_SHIFT) + scaled_drive;
        if (!rst_n) begin
            state_real_q9 <= 0;
            state_imag_q9 <= 0;
            real_remainder <= 0;
            imag_remainder <= 0;
        end else if (update_real) begin
            state_real_q9 <= state_real_q9 + (rounded_increment >>> 17);
            real_remainder <= new_remainder;
        end else if (update_imag) begin
            state_imag_q9 <= state_imag_q9 + (rounded_increment >>> 17);
            imag_remainder <= new_remainder;
        end
    end
endmodule
