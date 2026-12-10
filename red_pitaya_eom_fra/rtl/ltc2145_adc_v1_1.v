`timescale 1ns / 1ps
// The stock v1.1 LTC2145 has 14 physical wires per input. Its D0..D13
// occupy the upper 14 positions of the shared Red Pitaya digital adapter.
module ltc2145_adc_v1_1 (
    input wire aclk,
    input wire [13:0] adc_dat_a, adc_dat_b,
    output wire adc_csn,
    output wire [31:0] m_axis_tdata,
    output wire m_axis_tvalid
);
    axis_red_pitaya_adc adc (
        .aclk(aclk), .adc_csn(adc_csn),
        .adc_dat_a({adc_dat_a, 2'b00}), .adc_dat_b({adc_dat_b, 2'b00}),
        .m_axis_tdata(m_axis_tdata), .m_axis_tvalid(m_axis_tvalid)
    );
endmodule
