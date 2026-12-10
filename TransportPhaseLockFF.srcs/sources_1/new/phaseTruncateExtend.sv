`timescale 1ns / 1ps
//////////////////////////////////////////////////////////////////////////////////
// Company: 
// Engineer: 
// 
// Create Date: 12/09/2026 02:27:17 PM
// Design Name: 
// Module Name: phaseTruncateExtend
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


module phaseTruncateExtend(
    input wire [8*32-1:0] din,
    output wire [8*12-1:0] dout
    );
    
    genvar i;
    generate
        for (i=0; i < 8; i = i + 1) begin
            assign dout[i*12 +: 12] = {{2{din[i*32+31]}}, din[i*32+22 +: 10]};
        end
    endgenerate 
endmodule
