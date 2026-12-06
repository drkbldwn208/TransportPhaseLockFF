`timescale 1ns / 1ps
// Frequency-only discriminator: average consecutive wrapped phase increments.
// Phase: 2^18 codes/turn at 245.76 MS/s. Frequency: 1.96608 GHz / 2^32
// = 0.457763671875 Hz/code, positive for reference frequency above the beat.
module laser_pll_frequency (
    input wire clk,
    input wire rst_n,
    input wire signed [17:0] measured_phase,
    input wire phase_valid,
    input wire [4:0] average_log2,
    output reg signed [31:0] frequency_error,
    output reg estimate_valid,
    output reg estimate_strobe,
    output reg signed [17:0] phase_step,
    output reg sample_fault
);
    reg [4:0] active_log2;
    reg [15:0] last_count, count;
    reg signed [17:0] previous_phase;
    reg previous_valid, step_valid;
    // Subtraction in 18 bits wraps exactly at +/-pi. Do this BEFORE averaging:
    // decimating phase first would reduce the unambiguous frequency range.
    wire signed [17:0] step_now = previous_phase - measured_phase;
    reg signed [33:0] accumulator, block_sum;
    wire signed [33:0] sum_now = accumulator + {{16{phase_step[17]}},phase_step};
    reg [4:0] block_log2;
    reg block_valid;

    // Separate magnitude, rounding, shift and sign stages keep wide arithmetic
    // out of the 245.76 MHz accumulator feedback path. No sample memory/DSPs.
    reg [33:0] magnitude, rounding;
    reg [34:0] rounded_magnitude, scaled_magnitude;
    reg negative1, negative2, negative3;
    reg [3:0] left1, left2;
    reg [2:0] right1, right2;
    reg magnitude_valid, rounded_valid, scaled_valid;

    always @(posedge clk) begin
        if (!rst_n) begin
            active_log2 <= 5'd31;
            last_count <= 0;
            count <= 0;
            previous_phase <= 0;
            previous_valid <= 0;
            phase_step <= 0;
            step_valid <= 0;
            accumulator <= 0;
            block_sum <= 0;
            block_log2 <= 0;
            block_valid <= 0;
            magnitude <= 0;
            rounding <= 0;
            rounded_magnitude <= 0;
            scaled_magnitude <= 0;
            negative1 <= 0;
            negative2 <= 0;
            negative3 <= 0;
            left1 <= 0;
            left2 <= 0;
            right1 <= 0;
            right2 <= 0;
            magnitude_valid <= 0;
            rounded_valid <= 0;
            scaled_valid <= 0;
            frequency_error <= 0;
            estimate_valid <= 0;
            estimate_strobe <= 0;
            sample_fault <= 0;
        end else if (!phase_valid || average_log2 != active_log2 || average_log2 > 16) begin
            // Never divide a phase difference across a missing sample by one
            // clock. Discard partial/pending blocks and require a fresh pair.
            active_log2 <= average_log2;
            last_count <= (17'd1 << average_log2)-1'b1;
            count <= 0;
            previous_valid <= 0;
            phase_step <= 0;
            step_valid <= 0;
            accumulator <= 0;
            block_valid <= 0;
            magnitude_valid <= 0;
            rounded_valid <= 0;
            scaled_valid <= 0;
            frequency_error <= 0;
            estimate_valid <= 0;
            estimate_strobe <= 0;
            if ((!phase_valid && previous_valid) || average_log2 > 16)
                sample_fault <= 1;
        end else begin
            previous_phase <= measured_phase;
            previous_valid <= 1;
            phase_step <= previous_valid ? step_now : 18'sd0;
            step_valid <= previous_valid;

            block_valid <= 0;
            if (step_valid) begin
                if (count == last_count) begin
                    block_sum <= sum_now;
                    block_log2 <= active_log2;
                    block_valid <= 1;
                    accumulator <= 0;
                    count <= 0;
                end else begin
                    accumulator <= sum_now;
                    count <= count + 1'b1;
                end
            end

            magnitude_valid <= block_valid;
            if (block_valid) begin
                magnitude <= block_sum[33] ? -block_sum : block_sum;
                negative1 <= block_sum[33];
                // Desired conversion is sum * 2^11 / 2^average_log2.
                // For windows >2048, round halves away from zero. Otherwise
                // conversion is an exact left shift, with no bits discarded.
                left1 <= block_log2 < 11 ? 11-block_log2 : 0;
                right1 <= block_log2 > 11 ? block_log2-11 : 0;
                rounding <= block_log2 > 11 ? (34'd1 << (block_log2-12)) : 0;
            end
            rounded_valid <= magnitude_valid;
            if (magnitude_valid) begin
                rounded_magnitude <= {1'b0,magnitude}+{1'b0,rounding};
                negative2 <= negative1;
                left2 <= left1;
                right2 <= right1;
            end
            scaled_valid <= rounded_valid;
            if (rounded_valid) begin
                scaled_magnitude <= right2 != 0 ? rounded_magnitude >> right2 :
                                                 rounded_magnitude << left2;
                negative3 <= negative2;
            end
            estimate_strobe <= scaled_valid;
            if (scaled_valid) begin
                frequency_error <= negative3 ? -$signed(scaled_magnitude[31:0]) :
                                               $signed(scaled_magnitude[31:0]);
                estimate_valid <= 1;
            end
        end
    end
endmodule
