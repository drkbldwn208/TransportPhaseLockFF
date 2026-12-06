`timescale 1ns / 1ps
//////////////////////////////////////////////////////////////////////////////////
// Company: 
// Engineer: 
// 
// Create Date: 12/03/2026 05:33:03 PM
// Design Name: 
// Module Name: intermediate_g2_clock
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


module decimated_g2_clock #(
    ) (
    input wire clk,
    input wire gpio_clk,
    input wire gpio_sync,
    input wire [15:0] gpio_divisor,
    output reg intermediate_clk
    );
    
    wire sync;
    wire [15:0] divisor;
    reg [15:0] counter_reg;
    reg [15:0] divisor_reg;
    wire [15:0] valid_divisor; 
    assign valid_divisor = (divisor == 16'b0) ? 16'b1 : divisor;
    
    gpio_word_cdc  #(
        .WIDTH(1),
        .INITIAL_WORD(0)
    ) sync_cdc (
        .gpio_clk(gpio_clk),
        .gpio_word(gpio_sync),
        .clk(clk),
        .pl_word(sync)
    );
    
    gpio_word_cdc #(
        .WIDTH(16),
        .INITIAL_WORD(0) 
    ) divisor_cdc (
        .gpio_clk(gpio_clk),
        .gpio_word(gpio_divisor),
        .clk(clk),
        .pl_word(divisor)
    );
        
    
    always @(posedge clk) begin
        if (sync) begin
            counter_reg <= 16'b0;
            intermediate_clk <= 1'b0;
            divisor_reg <= valid_divisor;
        end else begin
            if (counter_reg == divisor_reg - 16'b1) begin
                counter_reg <= 16'b0;
                divisor_reg <= valid_divisor;
                intermediate_clk <= ~intermediate_clk;
            end else begin
                counter_reg <= counter_reg + 16'b1; 
            end
        end         
    end
    
endmodule
