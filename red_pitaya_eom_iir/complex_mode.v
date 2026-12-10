`timescale 1ns / 1ps

// One damped oscillator driven by the four-sample average of ADC IN1.
// Once per sample: state_next = pole * state + drive_gain * input.
// Its real part is the contribution to DAC OUT1. The imaginary part is
// internal oscillator state; these signals are not the two ADC channels.
module complex_mode #(
    parameter signed [17:0] POLE_REAL = 0,
    parameter signed [17:0] POLE_IMAG = 0,
    parameter signed [17:0] DRIVE_REAL = 0,
    parameter signed [17:0] DRIVE_IMAG = 0
    ) (
    input wire clk,
    input wire rst_n,
    input wire update_state,
    input wire signed [24:0] input_q9,
    output reg signed [24:0] state_real_q9
    );

    reg signed [24:0] state_imag_q9;
    // Q9 state times Q17 coefficient gives a signed product with 26 fractional bits.
    reg signed [42:0] real_times_real, imag_times_imag;
    reg signed [42:0] real_times_imag, imag_times_real;
    reg signed [42:0] drive_real_product, drive_imag_product;
    reg signed [43:0] rotated_real, rotated_imag;
    reg signed [43:0] drive_real_delayed, drive_imag_delayed;
    localparam signed [43:0] HALF_Q17 = 44'sd65536;

    // These registers run every 125 MHz clock. Only the result at update_state
    // feeds back, giving the two arithmetic stages time to finish within four clocks.
    always @(posedge clk) begin
        real_times_real <= state_real_q9 * POLE_REAL;
        imag_times_imag <= state_imag_q9 * POLE_IMAG;
        real_times_imag <= state_real_q9 * POLE_IMAG;
        imag_times_real <= state_imag_q9 * POLE_REAL;
        drive_real_product <= input_q9 * DRIVE_REAL;
        drive_imag_product <= input_q9 * DRIVE_IMAG;

        rotated_real <= real_times_real - imag_times_imag;
        rotated_imag <= real_times_imag + imag_times_real;
        drive_real_delayed <= drive_real_product;
        drive_imag_delayed <= drive_imag_product;

        if (!rst_n) begin
            state_real_q9 <= 0;
            state_imag_q9 <= 0;
        end else if (update_state) begin
            state_real_q9 <= (rotated_real + drive_real_delayed + HALF_Q17) >>> 17;
            state_imag_q9 <= (rotated_imag + drive_imag_delayed + HALF_Q17) >>> 17;
        end
    end
endmodule
