`timescale 1ns / 1ps
//////////////////////////////////////////////////////////////////////////////////
// Company: 
// Engineer: 
// 
// Create Date: 12/09/2026 02:32:27 PM
// Design Name: 
// Module Name: phaseTruncateExtendWrapper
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


module phaseTruncateExtendWrapper(
    input wire [32*8-1:0] din,
    output wire [12*8-1:0] dout
    );
    
    phaseTruncateExtend extend (
        .din(din),
        .dout(dout)
    );
    
    
endmodule
