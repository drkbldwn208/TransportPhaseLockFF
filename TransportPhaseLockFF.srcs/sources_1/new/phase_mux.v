`timescale 1ns / 1ps
//////////////////////////////////////////////////////////////////////////////////
// Company: 
// Engineer: 
// 
// Create Date: 12/09/2026 02:36:20 PM
// Design Name: 
// Module Name: phase_mux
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


module phase_mux(
    input wire clk,
    input wire [8*12-1:0] ref_phase,
    input wire [8*12-1:0] fpga_phase,
    
    input wire gpio_clk,
    input wire gpio_sel,
    
    output wire [8*12-1:0] phase_out
    );
    
    reg sel_stable;
    wire sel;
    
    gpio_word_cdc #(
        .WIDTH(1),
        .INITIAL_WORD(0)
        ) sel_cdc (
        .gpio_clk(gpio_clk),
        .gpio_word(gpio_sel),
        .clk(clk),
        .pl_word(sel)
    );
    
    always @(posedge clk) begin
        sel_stable <= sel;
    end
    
    assign phase_out = (sel_stable) ? fpga_phase : ref_phase;
     
endmodule
