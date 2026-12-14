`timescale 1ns / 1ps

// STEMlab 125-14 v1.1, IN1 -> OUT1. A unity path carries the broadband
// signal. The three profiles share poles, states and multipliers.
module falc_equalizer(
    input wire clk,
    input wire rst_n,
    input wire [31:0] adc_data,
    input wire [1:0] mode, profile,
    output wire [31:0] dac_data,
    output reg clipped
    );

    localparam [1:0] MODE_MUTE = 0, MODE_BYPASS = 1, MODE_FILTER = 2;
    localparam signed [35:0] DAC_MAX_Q9 = 8191 * 512;
    localparam signed [35:0] DAC_MIN_Q9 = -8192 * 512;
    // Generated local parameters only. The instances and wiring are below.
    `include "controller_modes.svh"

    wire signed [13:0] adc_counts = adc_data[13:0];
    // One-hot strobes keep phase decoding off the multiplier input path.
    (* max_fanout = 36, fsm_encoding = "none" *) reg [3:0] sample_phase;
    wire latch_average = (sample_phase[3]);
    wire update_modes = (sample_phase[2]);
    wire latch_correction = (sample_phase[0]);
    reg signed [15:0] adc_sum;
    reg signed [24:0] average_q9;

    // One correction sample per four ADC samples. Multiply their sum by
    // 512/4 to express the average in ADC codes with 9 fractional bits.
    always @(posedge clk) begin
        if (!rst_n) begin
            sample_phase <= 4'b0001;
            adc_sum <= 0;
            average_q9 <= 0;
        end else begin
            sample_phase <= {sample_phase[2:0], sample_phase[3]};
            if (latch_average) begin
                average_q9 <= ($signed(adc_sum) + adc_counts) <<< 7;
                adc_sum <= 0;
            end else begin
                adc_sum <= adc_sum + adc_counts;
            end
        end
    end

    // Each real pole or conjugate pair contributes a real correction in ADC codes with
    // nine fractional bits. Wide sums retain headroom up to the final DAC clip.
    localparam integer N_GROUPS = (N_MODES + 1 + 3) / 4;
    wire signed [35:0] terms_q9 [0:4*N_GROUPS-1];
    genvar m;
    for (m = 0; m < N_MODES; m = m + 1) begin : modes
        wire signed [24:0] real_q9;
        // Prepare the drive coefficient a clock ahead of the product.
        // Phase 3 selects the real coefficient for phase 0, and phase 0
        // selects the imaginary coefficient for phase 1.
        reg signed [17:0] drive_gain;
        always @(posedge clk) begin
            case (profile)
                1: drive_gain <= latch_correction ? LEGACY_DRIVE_IMAG[m] : LEGACY_DRIVE_REAL[m];
                2: drive_gain <= latch_correction ? DAMPED_DRIVE_IMAG[m] : DAMPED_DRIVE_REAL[m];
                default: drive_gain <= latch_correction ? RESTORED_DRIVE_IMAG[m] : RESTORED_DRIVE_REAL[m];
            endcase
        end

        complex_mode #(
            .POLE_REAL(POLE_REAL[m]), .POLE_IMAG(POLE_IMAG[m]),
            .DRIVE_SHIFT(DRIVE_SHIFT[m]), .POLE_SHIFT(POLE_SHIFT[m])
        ) oscillator (
            .clk(clk), .rst_n(rst_n), .imag_products(sample_phase[1]),
            .update_real(update_modes), .update_imag(latch_average),
            .drive_gain(drive_gain), .input_q9(average_q9), .state_real_q9(real_q9)
        );
        assign terms_q9[m] = $signed(real_q9);
    end

    reg signed [42:0] direct_product;
    reg signed [17:0] direct_gain;
    always @(posedge clk) begin
        case (profile)
            1: direct_gain <= LEGACY_DIRECT;
            2: direct_gain <= DAMPED_DIRECT;
            default: direct_gain <= RESTORED_DIRECT;
        endcase
        direct_product <= average_q9 * direct_gain;
    end
    assign terms_q9[N_MODES] = direct_product >>> DIRECT_FRAC;
    for (m = N_MODES + 1; m < 4*N_GROUPS; m = m + 1) begin : padding
        assign terms_q9[m] = 0;
    end

    reg signed [35:0] group_q9 [0:N_GROUPS-1];
    for (m = 0; m < N_GROUPS; m = m + 1) begin : groups
        always @(posedge clk) begin
            if (!rst_n)
                group_q9[m] <= 0;
            else if (latch_average)
                group_q9[m] <= (terms_q9[4*m] + terms_q9[4*m+1])
                             + (terms_q9[4*m+2] + terms_q9[4*m+3]);
        end
    end
    reg signed [35:0] group_sum_q9;
    integer g;
    always @* begin
        group_sum_q9 = 0;
        for (g = 0; g < N_GROUPS; g = g + 1)
            group_sum_q9 = group_sum_q9 + group_q9[g];
    end
    reg signed [35:0] correction_q9;
    always @(posedge clk) begin
        if (!rst_n)
            correction_q9 <= 0;
        else if (latch_correction)
            correction_q9 <= group_sum_q9;
    end

    // Align the full-rate input with the baseband phase of the averaged,
    // pipelined and held correction. The IIR keeps running in every mode.
    reg signed [13:0] input_delay [0:8];
    reg signed [35:0] command_q9;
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
                          + ((mode == MODE_FILTER) ? correction_q9 : 36'sd0);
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
                dac_counts <= (command_q9 + 36'sd256) >>> 9;
            end
        end
    end

    // Converter adapter uses one signed, right-aligned 16-bit lane per output.
    assign dac_data = {16'd0, {2{dac_counts[13]}}, dac_counts};
endmodule
