`timescale 1ns / 1ps
//////////////////////////////////////////////////////////////////////////////////
// Company: 
// Engineer: 
// 
// Create Date: 03/03/2026 03:34:45 PM
// Design Name: 
// Module Name: PIController_8Lane_Wrapper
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


module PIController_Wrapper #(
    parameter CONTROL_WIDTH = 32,
    parameter ERROR_WIDTH = 20,
    parameter KP_WIDTH = 16,
    parameter KI_WIDTH = 16
    )(
    (* X_INTERFACE_PARAMETER = "ASSOCIATED_BUSIF control_out:probe_in:phase_out, ASSOCIATED_RESET rst_n" *)
    input wire clk,
    input wire rst_n,
    input wire [ERROR_WIDTH*8 - 1:0] error_signal_unfolded,
    input wire [KP_WIDTH - 1:0] kp_in,
    input wire [KI_WIDTH - 1:0] ki_in,
    input wire [4:0] kp_right_bit_shift_in,
    input wire [4:0] ki_right_bit_shift_in,
    output wire [CONTROL_WIDTH*8 - 1:0] control_output,
    input wire loop_en,
    input wire integrator_gpio_rst,
    output wire [CONTROL_WIDTH*8 - 1:0] control_out_tdata,
    output wire control_out_tvalid,
    input wire control_out_tready,

    input wire gpio_clk,
    input wire [1:0] gpio_mode,
    input wire [KP_WIDTH+4:0] gpio_kp_phase,

    input wire [CONTROL_WIDTH*8-1:0] probe_in_tdata,
    input wire probe_in_tvalid,
    output wire probe_in_tready,
    output wire [CONTROL_WIDTH*8-1:0] phase_out_tdata,
    output wire phase_out_tvalid,
    input wire phase_out_tready
    );
    
   wire [ERROR_WIDTH*8 - 1:0] error_in;
   assign error_in = loop_en ? error_signal_unfolded : 96'b0;
   assign control_out_tdata = control_output;
   assign control_out_tvalid = 1'b1;    

  // GPIO14 ch1 packs signed phase gain [15:0] and left shift [20:16].
  // GPIO0 ch2 bit 0 enables direct phase feedback.
  wire [KP_WIDTH+5:0] phase_config;
  wire phase_en = phase_config[0];
  wire [CONTROL_WIDTH*8-1:0] phase_p;

  gpio_word_cdc #(
    .WIDTH(KP_WIDTH+6),
    .INITIAL_WORD(0)
  ) phase_cdc (
    .gpio_clk(gpio_clk),
    .gpio_word({gpio_kp_phase, gpio_mode[0]}),
    .clk(clk),
    .pl_word(phase_config)
  );

  PIController_8Lane #(
    .CONTROL_WIDTH(CONTROL_WIDTH),
    .ERROR_WIDTH(ERROR_WIDTH),
    .KP_WIDTH(KP_WIDTH),
    .KI_WIDTH(KI_WIDTH)
    ) PIControllerInst (
    .clk(clk),
    .rst_n(rst_n),
    .error_in(error_in),
    .kp_in(kp_in),
    .ki_in(ki_in),
    .kp_bit_shift_right(kp_right_bit_shift_in),
    .ki_bit_shift_right(ki_right_bit_shift_in),
    .control_out(control_output),
    .kp_phase_in(phase_config[KP_WIDTH:1]),
    .kp_phase_bit_shift_left(phase_config[KP_WIDTH+5:KP_WIDTH+1]),
    .phase_out(phase_p),
    .integrator_gpio_rst(integrator_gpio_rst)
  );

  // Flush the error, product and shift stages on disable or integrator reset.
  // The original PI freezes its input register while integrator reset is high.
  reg [2:0] phase_valid;
  wire run_phase = phase_en && loop_en && !integrator_gpio_rst;
  always @(posedge clk) begin
    if (!rst_n || !run_phase)
      phase_valid <= 0;
    else
      phase_valid <= {phase_valid[1:0], 1'b1};
  end

  // Only for the actuator accumulator, which ties ready high.
  // Preserve the old probe timing in bypass. Feedback runs even without a probe.
  assign probe_in_tready = phase_out_tready;
  assign phase_out_tvalid = phase_en ? rst_n : probe_in_tvalid;

  genvar i;
  generate
    for (i = 0; i < 8; i = i + 1) begin : phase_sum
      wire [CONTROL_WIDTH-1:0] probe = probe_in_tdata[i*CONTROL_WIDTH +: CONTROL_WIDTH];
      wire [CONTROL_WIDTH-1:0] correction = phase_p[i*CONTROL_WIDTH +: CONTROL_WIDTH];
      reg [CONTROL_WIDTH-1:0] combined;

      always @(posedge clk) begin
        if (!rst_n)
          combined <= 0;
        else if (phase_out_tready)
          combined <= (probe_in_tvalid ? probe : 0)
                    + (run_phase && phase_valid[2] ? correction : 0);
      end

      assign phase_out_tdata[i*CONTROL_WIDTH +: CONTROL_WIDTH] = phase_en ? combined : probe;
    end
  endgenerate

endmodule
