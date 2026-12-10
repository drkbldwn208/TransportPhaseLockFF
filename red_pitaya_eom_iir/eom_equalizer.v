`timescale 1ns / 1ps

// STEMlab 125-14 v1.1, IN1 -> OUT1. A unity path carries the broadband
// signal. Three parallel IIR modes add the measured EOM resonance corrections.
module eom_equalizer(
    input wire clk,
    input wire rst_n,
    input wire [31:0] adc_data,
    input wire [1:0] mode,
    output wire [31:0] dac_data,
    output reg clipped
    );

    localparam [1:0] MODE_MUTE = 0, MODE_BYPASS = 1, MODE_FILTER = 2;
    localparam signed [27:0] DAC_MAX_Q9 = 8191 * 512;
    localparam signed [27:0] DAC_MIN_Q9 = -8192 * 512;
    // Generated local parameters only. The instances and wiring are below.
    `include "modes.vh"

    wire signed [13:0] adc_counts = adc_data[13:0];
    reg [1:0] sample_phase;
    wire latch_average = (sample_phase == 2'd3);
    wire update_modes = (sample_phase == 2'd2);
    wire latch_correction = (sample_phase == 2'd0);
    reg signed [15:0] adc_sum;
    reg signed [24:0] average_q9;

    // One correction sample per four ADC samples. Multiply their sum by
    // 512/4 to express the average in ADC codes with 9 fractional bits.
    always @(posedge clk) begin
        if (!rst_n) begin
            sample_phase <= 0;
            adc_sum <= 0;
            average_q9 <= 0;
        end else begin
            sample_phase <= sample_phase + 2'd1;
            if (latch_average) begin
                average_q9 <= ($signed(adc_sum) + adc_counts) <<< 7;
                adc_sum <= 0;
            end else begin
                adc_sum <= adc_sum + adc_counts;
            end
        end
    end

    wire signed [24:0] lower_doublet_q9;
    complex_mode #(
        .POLE_REAL(LOWER_POLE_REAL),
        .POLE_IMAG(LOWER_POLE_IMAG),
        .DRIVE_REAL(LOWER_DRIVE_REAL),
        .DRIVE_IMAG(LOWER_DRIVE_IMAG)
    ) lower_doublet_mode (
        .clk(clk),
        .rst_n(rst_n),
        .update_state(update_modes),
        .input_q9(average_q9),
        .state_real_q9(lower_doublet_q9)
    );

    wire signed [24:0] upper_doublet_q9;
    complex_mode #(
        .POLE_REAL(UPPER_POLE_REAL),
        .POLE_IMAG(UPPER_POLE_IMAG),
        .DRIVE_REAL(UPPER_DRIVE_REAL),
        .DRIVE_IMAG(UPPER_DRIVE_IMAG)
    ) upper_doublet_mode (
        .clk(clk),
        .rst_n(rst_n),
        .update_state(update_modes),
        .input_q9(average_q9),
        .state_real_q9(upper_doublet_q9)
    );

    wire signed [24:0] high_frequency_q9;
    complex_mode #(
        .POLE_REAL(HIGH_POLE_REAL),
        .POLE_IMAG(HIGH_POLE_IMAG),
        .DRIVE_REAL(HIGH_DRIVE_REAL),
        .DRIVE_IMAG(HIGH_DRIVE_IMAG)
    ) high_frequency_mode (
        .clk(clk),
        .rst_n(rst_n),
        .update_state(update_modes),
        .input_q9(average_q9),
        .state_real_q9(high_frequency_q9)
    );

    reg signed [42:0] direct_product;
    reg signed [26:0] doublet_sum_q9, high_and_direct_q9;
    reg signed [27:0] correction_q9;

    always @(posedge clk) begin
        direct_product <= average_q9 * DIRECT_GAIN;
        if (!rst_n) begin
            doublet_sum_q9 <= 0;
            high_and_direct_q9 <= 0;
            correction_q9 <= 0;
        end else begin
            if (latch_average) begin
                doublet_sum_q9 <= lower_doublet_q9 + upper_doublet_q9;
                high_and_direct_q9 <= high_frequency_q9 + (direct_product >>> 17);
            end
            if (latch_correction) begin
                correction_q9 <= doublet_sum_q9 + high_and_direct_q9;
            end
        end
    end

    // Align the full-rate input with the baseband phase of the averaged,
    // pipelined and held correction. The IIR keeps running in every mode.
    reg signed [13:0] input_delay [0:8];
    reg signed [27:0] command_q9;
    reg signed [13:0] dac_counts;
    integer stage;
    always @(posedge clk) begin
        input_delay[0] <= adc_counts;
        for (stage = 1; stage < 9; stage = stage + 1) begin
            input_delay[stage] <= input_delay[stage-1];
        end

        if (!rst_n || (mode != MODE_BYPASS && mode != MODE_FILTER)) begin
            command_q9 <= 0;
        end else begin
            command_q9 <= ($signed(input_delay[8]) <<< 9)
                          + ((mode == MODE_FILTER) ? correction_q9 : 28'sd0);
        end

        if (!rst_n) begin
            dac_counts <= 0;
            clipped <= 0;
        end else begin
            if (mode == MODE_MUTE) clipped <= 0;
            if (command_q9 > DAC_MAX_Q9) begin
                dac_counts <= 14'sd8191;
                clipped <= 1;
            end else if (command_q9 < DAC_MIN_Q9) begin
                dac_counts <= -14'sd8192;
                clipped <= 1;
            end else begin
                dac_counts <= (command_q9 + 28'sd256) >>> 9;
            end
        end
    end

    // Converter adapter uses one signed, right-aligned 16-bit lane per output.
    assign dac_data = {16'd0, {2{dac_counts[13]}}, dac_counts};
endmodule
