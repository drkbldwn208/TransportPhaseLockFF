`timescale 1ns / 1ps
//////////////////////////////////////////////////////////////////////////////////
// Company: 
// Engineer: 
// 
// Create Date: 12/15/2026 02:26:08 PM
// Design Name: 
// Module Name: transport_feedforward
// Project Name: 
// Target Devices: 
// Tool Versions: 
// Description: 
// 
// Dependencies: 
// 
// Revision:
// Revision 0.01 - File Created
// Additional Comments:
// 
//////////////////////////////////////////////////////////////////////////////////


module transport_feedforward(
    input wire clk,
    input wire gpio_clk,
    input wire [1:0] gpio_mode,
    input wire gpio_internal,
    input wire [31:0] center_fcw,
    input wire [31:0] ref_offset,
    input wire ref_active,
    
    output wire [31:0] actuator_fcw
    );
    
    wire [2:0] config_sync;
    
    gpio_word_cdc #(
        .WIDTH(3),
        .INITIAL_WORD(0)
    ) config_cdc (
        .gpio_clk(gpio_clk),
        .gpio_word({gpio_internal,gpio_mode}),
        .clk(clk),
        .pl_word(config_sync)
    );
    
    wire internal_reference = config_sync[2];
    wire feedforward_enable = config_sync[1];
    
    wire apply_feedforward = internal_reference && feedforward_enable && ref_active;
    
    assign actuator_fcw = center_fcw - (apply_feedforward ? ref_offset : 32'b0);
    
    
endmodule
