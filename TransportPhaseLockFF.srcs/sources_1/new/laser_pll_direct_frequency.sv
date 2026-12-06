`timescale 1ns / 1ps
// Slow integral controller ONLY for a direct piezo voltage input.
// Error is the slope-scaled frequency error in DAC codes. gain_word is Q0.32
// per 960 kHz update; slew_word is Q16 DAC codes per update. State retains
// fractional codes. Signal loss holds voltage; it must not integrate stale error.
module laser_pll_direct_frequency (
    input wire clk, rst_n, tick, arm,
    input wire signed [15:0] error_code, initial_code,
    input wire error_valid,
    input wire [31:0] gain_word, slew_word, limits_word,
    output reg signed [15:0] output_code,
    output reg saturated,
    output wire configured
);
    wire signed [15:0] lower = limits_word[15:0];
    wire signed [15:0] upper = limits_word[31:16];
    assign configured = lower<upper && slew_word!=0;
    reg armed;
    reg signed [48:0] state;
    reg signed [48:0] increment;
    reg signed [48:0] limited_increment;
    reg signed [49:0] candidate;
    reg [2:0] update;
    wire signed [48:0] max_step = $signed({1'b0,slew_word,16'b0});
    wire signed [48:0] low_state = $signed({{1{lower[15]}},lower,32'b0});
    wire signed [48:0] high_state = $signed({{1{upper[15]}},upper,32'b0});
    wire signed [15:0] start_code = initial_code<lower ? lower : initial_code>upper ? upper : initial_code;
    always @(posedge clk) begin
        if (!rst_n) begin
            armed<=0; state<=0; increment<=0; limited_increment<=0;
            candidate<=0; update<=0; output_code<=0; saturated<=0;
        end else begin
            armed<=arm;
            if (!arm || !configured) begin
                // A later valid configuration must initialize from initial_code
                // even if software had already asserted arm while unconfigured.
                armed<=0;
                update<=0;
                saturated<=0;
            end else if (!armed) begin
                state <= $signed({{1{start_code[15]}},start_code,32'b0});
                output_code<=start_code;
                update<=0;
                saturated<=0;
            end else begin
                update <= {update[1:0],tick && error_valid};
                if (tick && error_valid) increment <= error_code * $signed({1'b0,gain_word});
                if (update[0]) limited_increment <= increment>max_step ? max_step : increment < -max_step ? -max_step : increment;
                if (update[1]) candidate <= $signed({state[48],state}) + $signed({limited_increment[48],limited_increment});
                if (update[2]) begin
                    saturated <= candidate>high_state || candidate<low_state;
                    if (candidate>high_state) begin state<=high_state; output_code<=upper; end
                    else if (candidate<low_state) begin state<=low_state; output_code<=lower; end
                    else begin state<=candidate[48:0]; output_code<=candidate[47:32]; end
                end
            end
        end
    end
endmodule
