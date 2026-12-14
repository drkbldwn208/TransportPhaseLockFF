`timescale 1ns / 1ps

// IN1 -> OUT1 is the standalone feedback equalizer. OUT2 drives the
// independent probe. The recorder samples physical IN1 and IN2 together.
module eom_falc_controller (
    (* X_INTERFACE_INFO = "xilinx.com:signal:clock:1.0 clk CLK",
       X_INTERFACE_PARAMETER = "ASSOCIATED_BUSIF m_axis, ASSOCIATED_RESET rst_n, FREQ_HZ 125000000" *)
    input wire clk,
    (* X_INTERFACE_INFO = "xilinx.com:signal:reset:1.0 rst_n RST",
       X_INTERFACE_PARAMETER = "POLARITY ACTIVE_LOW" *)
    input wire rst_n,
    input wire [1:0] mode,
    input wire [31:0] fcw,
    input wire [12:0] amplitude,
    input wire arm,
    input wire [31:0] sample_count,
    input wire [31:0] adc_data,
    output wire [31:0] dac_data,
    output wire [15:0] eq_status,
    output wire [4:0] status,
    (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 m_axis TDATA" *)
    output wire [31:0] m_axis_tdata,
    (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 m_axis TKEEP" *)
    output wire [3:0] m_axis_tkeep,
    (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 m_axis TVALID" *)
    output wire m_axis_tvalid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 m_axis TLAST" *)
    output wire m_axis_tlast,
    (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 m_axis TREADY" *)
    input wire m_axis_tready
);
    wire [31:0] equalizer_output;
    wire [31:0] probe_output;
    wire clipped;
    assign dac_data = {probe_output[15:0], equalizer_output[15:0]};
    // High bits identify the 210/336 kHz compensator; bit 3 identifies IN1 -> OUT1.
    assign eq_status = {12'hc21, 1'b1, mode, clipped};

    falc_equalizer equalizer (
        .clk(clk), .rst_n(rst_n), .mode(mode), .adc_data(adc_data),
        .dac_data(equalizer_output), .clipped(clipped)
    );

    // Both physical pickoffs pass through identical CIC filters before DMA.
    eom_fra_core recorder (
        .clk(clk), .rst_n(rst_n), .fcw(fcw), .amplitude(amplitude),
        .arm(arm), .sample_count(sample_count),
        .adc_data(adc_data),
        .dac_data(probe_output), .status(status),
        .m_axis_tdata(m_axis_tdata), .m_axis_tkeep(m_axis_tkeep),
        .m_axis_tvalid(m_axis_tvalid), .m_axis_tlast(m_axis_tlast),
        .m_axis_tready(m_axis_tready)
    );

endmodule
