`timescale 1ns / 1ps

// One pole pair. Every four ADC clocks, u := p*u + b*x.
// Keep real and imaginary state at the same sample time. Three multipliers
// evaluate the real part on phase 0 and the imaginary part on phase 1.
module complex_mode #(
    parameter signed [17:0] POLE_REAL = 0, POLE_IMAG = 0,
    parameter integer DRIVE_SHIFT = 0, POLE_SHIFT = 0
) (
    input wire clk, rst_n,
    input wire imag_products,       // high only on phase 1
    input wire update_real,         // high only on phase 2
    input wire update_imag,         // high only on phase 3
    input wire signed [17:0] drive_gain,
    input wire signed [24:0] input_q9,
    output reg signed [24:0] state_real_q9
);
    localparam [16:0] HALF_Q17 = 17'd65536;
    reg signed [24:0] state_imag_q9;
    wire signed [24:0] cos_state = imag_products ? state_imag_q9 : state_real_q9;
    wire signed [24:0] sin_state = imag_products ? state_real_q9 : state_imag_q9;

    reg signed [42:0] cos_product, sin_product, drive_product;
    // cos_product and sin_product refer to the preceding clock. On phase 1
    // form Re[(p-1)*u], then on phase 2 form Im[(p-1)*u]. Multiplication
    // by p-1 rather than p gives the narrow pole damping more precision.
    wire signed [43:0] rotated = imag_products ? (cos_product - sin_product)
                                              : (cos_product + sin_product);
    reg signed [41:0] rotation_q, drive_q;

    // The low 17 bits hold the rounding remainder biased by half a code.
    // Concatenating them to the old state turns the update into one
    // three-input sum. The top 25 bits give the rounded state and the
    // discarded fraction participates in the next update.
    reg [16:0] real_fraction, imag_fraction;
    wire signed [41:0] old_state = update_real ? {state_real_q9, real_fraction}
                                              : {state_imag_q9, imag_fraction};
    (* use_dsp = "no" *) wire signed [41:0] next_state = old_state + rotation_q + drive_q;

    always @(posedge clk) begin
        cos_product <= cos_state * POLE_REAL;
        sin_product <= sin_state * POLE_IMAG;
        drive_product <= input_q9 * drive_gain;
        rotation_q <= rotated >>> POLE_SHIFT;
        drive_q <= drive_product >>> DRIVE_SHIFT;
        if (!rst_n) begin
            state_real_q9 <= 0;
            state_imag_q9 <= 0;
            real_fraction <= HALF_Q17;
            imag_fraction <= HALF_Q17;
        end else if (update_real) begin
            {state_real_q9, real_fraction} <= next_state;
        end else if (update_imag) begin
            {state_imag_q9, imag_fraction} <= next_state;
        end
    end
endmodule
