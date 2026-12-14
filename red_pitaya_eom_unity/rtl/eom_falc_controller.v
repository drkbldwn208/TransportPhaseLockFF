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
    input wire [3:0] mode,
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
    // falc_control bits 3:2 select restored, legacy or damped. Bits 1:0
    // select mute, delayed bypass or equalization. Code 3 is reserved.
    wire [1:0] request_profile = mode[3:2];
    wire [1:0] request_mode = mode[1:0];
    reg [1:0] profile;
    reg [16:0] settle_count;
    reg filter_reset_n;
    wire busy = !settle_count[16];
    wire valid = request_profile == profile && request_mode != 3;
    wire [1:0] applied_mode = (busy || !valid) ? 2'd0 : request_mode;

    // A profile change is accepted only while requesting mute. Clear the
    // old states and run the new filter for 524 us before exposing OUT1.
    // The independently gated DDS and recorder keep running.
    always @(posedge clk) begin
        if (!rst_n) begin
            profile <= 0;
            settle_count <= 0;
            filter_reset_n <= 0;
        end else if (request_mode == 0 && request_profile != 3 && request_profile != profile) begin
            profile <= request_profile;
            settle_count <= 0;
            filter_reset_n <= 0;
        end else if (busy) begin
            settle_count <= settle_count + 1'b1;
            if (settle_count == 7)
                filter_reset_n <= 1;
        end
    end

    assign eq_status = {10'h358, busy, profile, applied_mode, clipped};
    falc_equalizer equalizer (
        .clk(clk), .rst_n(filter_reset_n), .mode(applied_mode), .profile(profile),
        .adc_data(adc_data), .dac_data(equalizer_output), .clipped(clipped)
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
