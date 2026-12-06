`timescale 1ns / 1ps
// Smoothly fade frequency-error feedback. 65535 denotes exact unity.
// Direct-voltage modes bypass this block: fading a voltage is not holding it.
module laser_pll_output_gain (
    input wire clk, rst_n,
    input wire signed [15:0] input_code,
    input wire input_valid, input_saturated,
    input wire [31:0] control,
    output reg signed [15:0] output_code,
    output reg output_valid, output_saturated,
    output wire ramping
);
    reg [15:0] gain;
    reg [19:0] counter;
    wire [4:0] interval = control[20:16]>20 ? 5'd20 : control[20:16];
    wire [19:0] mask = (21'd1<<interval)-1'b1;
    wire [16:0] multiplier = gain==65535 ? 17'd65536 : {1'b0,gain};
    reg signed [33:0] product;
    // Round both signs symmetrically (half codes away from zero). Arithmetic
    // truncation alone would add a negative mean to symmetric small noise.
    wire signed [33:0] rounded_product = product +
        (product[33] ? 34'sd32767 : 34'sd32768);
    reg [1:0] valid_pipe, saturation_pipe;
    assign ramping = gain!=control[15:0];
    always @(posedge clk) begin
        if (!rst_n) begin
            gain<=control[15:0]; counter<=0; product<=0;
            output_code<=0; output_valid<=0; output_saturated<=0;
            valid_pipe<=0; saturation_pipe<=0;
        end else begin
            counter<=(counter+1'b1)&mask;
            if (counter==mask) begin
                if (gain<control[15:0]) gain<=gain+1'b1;
                else if (gain>control[15:0]) gain<=gain-1'b1;
            end
            product<=input_code*$signed({1'b0,multiplier});
            valid_pipe<={valid_pipe[0],input_valid};
            saturation_pipe<={saturation_pipe[0],input_saturated};
            output_code<=rounded_product>>>16;
            output_valid<=valid_pipe[0]; output_saturated<=saturation_pipe[0];
        end
    end
endmodule
