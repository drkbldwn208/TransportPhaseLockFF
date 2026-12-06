`timescale 1ns / 1ps
// Vivado 2024.1 block-design module references require a Verilog top file.
module laser_pll_wrapper #(
    parameter integer STAGE3_RANGE_SHIFT = 0
) (
    (* X_INTERFACE_PARAMETER = "ASSOCIATED_BUSIF s_axis:m_axis, ASSOCIATED_RESET rst_n" *)
    input wire clk,
    (* X_INTERFACE_PARAMETER = "POLARITY ACTIVE_LOW" *) input wire rst_n,
    input wire [127:0] s_axis_tdata,
    input wire s_axis_tvalid,
    output wire s_axis_tready,
    output wire [223:0] m_axis_tdata,
    output wire m_axis_tvalid,
    input wire m_axis_tready,
    input wire [31:0] frequency_low,
    input wire [31:0] frequency_high,
    input wire [31:0] control,
    input wire [31:0] phase_offset,
    input wire [31:0] acquisition_control,
    input wire [31:0] test_dc,
    input wire [31:0] tracking_control,
    output wire [31:0] tracking_status,
    input wire [31:0] scan_range, scan_rate, scan_control, gain_control,
    input wire [31:0] direct_gain, direct_limits, direct_slew,
    input wire [31:0] iir_control, iir_b0, iir_b1, iir_pole,
    output wire [31:0] iir_status,
    output wire [31:0] phase_status,
    output wire [31:0] frequency_status,
    output wire [31:0] acquisition_status,
    output wire [31:0] fft_status,
    output wire signed [23:0] monitor_i, monitor_q,
    output wire monitor_valid
);
    laser_pll #(.STAGE3_RANGE_SHIFT(STAGE3_RANGE_SHIFT)) detector (
        .clk(clk), .rst_n(rst_n), .s_axis_tdata(s_axis_tdata),
        .s_axis_tvalid(s_axis_tvalid), .s_axis_tready(s_axis_tready),
        .m_axis_tdata(m_axis_tdata), .m_axis_tvalid(m_axis_tvalid),
        .m_axis_tready(m_axis_tready), .frequency_low(frequency_low),
        .frequency_high(frequency_high), .control(control), .phase_offset(phase_offset),
        .acquisition_control(acquisition_control), .test_dc(test_dc),
        .tracking_control(tracking_control), .tracking_status(tracking_status),
        .scan_range(scan_range), .scan_rate(scan_rate), .scan_control(scan_control), .gain_control(gain_control),
        .direct_gain(direct_gain), .direct_limits(direct_limits), .direct_slew(direct_slew),
        .iir_control(iir_control), .iir_b0(iir_b0), .iir_b1(iir_b1), .iir_pole(iir_pole), .iir_status(iir_status),
        .phase_status(phase_status), .frequency_status(frequency_status),
        .acquisition_status(acquisition_status), .fft_status(fft_status),
        .monitor_i(monitor_i), .monitor_q(monitor_q), .monitor_valid(monitor_valid)
    );
endmodule
