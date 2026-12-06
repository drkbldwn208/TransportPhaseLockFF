`timescale 1ns / 1ps
// Real ADC -> coherent quadrature mixer -> FIR -> atan2 -> frequency error.
// All ports, including GPIO controls, use the 245.76 MHz RF fabric clock.
module laser_pll #(
    // Retained only for saved block-design parameter compatibility.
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
    output reg signed [23:0] monitor_i, monitor_q,
    output reg monitor_valid
);
    wire enable = control[0];
    wire clear = control[3];
    wire [15:0] minimum_amplitude = control[31:16];
    wire [143:0] mixed_i, mixed_q;
    wire mixed_valid, frequency_ack;
    wire [47:0] committed_frequency;
    // NCO always runs, even while the phase detector/output are disabled.
    laser_pll_mixer mixer (
        .clk(clk), .rst_n(rst_n), .adc_data(s_axis_tdata), .adc_valid(s_axis_tvalid),
        .frequency_low(frequency_low), .frequency_high(frequency_high),
        .i_data(mixed_i), .q_data(mixed_q), .mixed_valid(mixed_valid),
        .frequency_ack(frequency_ack), .committed_frequency(committed_frequency)
    );
    assign s_axis_tready = 1'b1;
    wire detector_rst_n = rst_n && enable && !clear;
    // Preserve the old FIR's seven-clock qualification after enabling the
    // detector, even though its observation copy now runs while muted.
    reg [6:0] detector_warmup;
    always @(posedge clk) begin
        if (!detector_rst_n) detector_warmup <= 0;
        else detector_warmup <= {detector_warmup[5:0], 1'b1};
    end
    wire signed [23:0] filtered_i, filtered_q;
    wire filtered_valid, filtered_q_valid;
    // Keep I/Q available when the acquisition DAC is muted for analog locking.
    // CORDIC, frequency acquisition and DAC enable/reset behavior is unchanged.
    laser_pll_fir filter_i (.clk(clk), .rst_n(rst_n && !clear), .samples(mixed_i),
        .samples_valid(mixed_valid), .filtered(filtered_i), .filtered_valid(filtered_valid));
    laser_pll_fir filter_q (.clk(clk), .rst_n(rst_n && !clear), .samples(mixed_q),
        .samples_valid(mixed_valid), .filtered(filtered_q), .filtered_valid(filtered_q_valid));
    // Observation-only registers isolate recorder routing from the control path.
    always @(posedge clk) begin
        if (!rst_n || clear) begin
            monitor_i <= 0;
            monitor_q <= 0;
            monitor_valid <= 0;
        end else begin
            monitor_i <= filtered_i;
            monitor_q <= filtered_q;
            monitor_valid <= filtered_valid && filtered_q_valid;
        end
    end
    wire [23:0] abs_i = filtered_i[23] ? -filtered_i : filtered_i;
    wire [23:0] abs_q = filtered_q[23] ? -filtered_q : filtered_q;
    // Max norm avoids a square root. Threshold is post-mixer ADC counts;
    // for a sinusoid the mixed vector amplitude is approximately ADC peak/2.
    wire amplitude_good = ((abs_i >= {minimum_amplitude,8'b0}) ||
                           (abs_q >= {minimum_amplitude,8'b0})) && (abs_i != 0 || abs_q != 0);
    wire signed [17:0] measured_phase;
    wire phase_valid;
    laser_pll_cordic phase_extractor (.clk(clk), .rst_n(detector_rst_n),
        .i_sample(filtered_i), .q_sample(filtered_q),
        .sample_valid(filtered_valid && filtered_q_valid && amplitude_good && detector_warmup[6]),
        .phase(measured_phase), .phase_valid(phase_valid));

    wire signed [31:0] fine_frequency;
    wire fine_valid;
    laser_pll_frequency frequency_detector (.clk(clk), .rst_n(detector_rst_n),
        .measured_phase(measured_phase), .phase_valid(phase_valid),
        .average_log2(tracking_control[4:0]), .frequency_error(fine_frequency),
        .estimate_valid(fine_valid), .estimate_strobe(), .phase_step(), .sample_fault());
    wire [9:0] fft_bin;
    wire fft_valid;
    wire [31:0] raw_fft_status;
    laser_pll_fft coarse_estimator (.clk(clk), .rst_n(rst_n && !clear),
        .adc_data(s_axis_tdata), .adc_valid(s_axis_tvalid),
        .minimum_peak(acquisition_control[31:16]), .peak_bin(fft_bin),
        .estimate_valid(fft_valid), .fft_status(raw_fft_status));
    // New control semantics require a new ABI: old A7 helpers must not be used.
    assign fft_status={8'hb0,raw_fft_status[23:0]};
    wire signed [15:0] output_target;
    wire output_valid, output_saturated, direct_mode;
    wire [31:0] acquisition_word;
    laser_pll_acquisition acquisition (.clk(clk), .rst_n(detector_rst_n), .ready(m_axis_tready),
        .acquisition_control(acquisition_control), .test_dc(test_dc), .control(control), .slope_gain(phase_offset),
        .reference_frequency(committed_frequency), .fft_bin(fft_bin), .fft_valid(fft_valid),
        .fine_frequency(fine_frequency), .fine_valid(fine_valid),
        .scan_range(scan_range), .scan_rate(scan_rate), .scan_control(scan_control), .gain_control(gain_control),
        .direct_gain(direct_gain), .direct_limits(direct_limits), .direct_slew(direct_slew),
        .applied_code(m_axis_tdata[15:0]), .filter_enabled(iir_control[0]),
        .dac_target(output_target), .output_valid(output_valid), .output_saturated(output_saturated),
        .acquisition_status(acquisition_word), .scan_status(tracking_status), .direct_mode(direct_mode));
    assign acquisition_status={m_axis_tdata[15:0],acquisition_word[15:0]};
    wire signed [15:0] compensated_target;
    wire compensated_valid, compensated_saturated;
    laser_pll_iir compensator (.clk(clk), .rst_n(rst_n),
        .input_code(output_target), .input_valid(output_valid), .input_saturated(output_saturated),
        .control({iir_control[31:1],iir_control[0] && !direct_mode}), .b0_word(iir_b0), .b1_word(iir_b1), .pole_word(iir_pole),
        .output_code(compensated_target), .output_valid(compensated_valid),
        .output_saturated(compensated_saturated), .status(iir_status));
    wire saturated, stalled;
    laser_pll_dac dac_output (.clk(clk), .rst_n(rst_n), .enable(enable), .clear(clear),
        .dac_target(compensated_target), .target_valid(compensated_valid), .target_saturated(compensated_saturated),
        .m_axis_tdata(m_axis_tdata), .m_axis_tvalid(m_axis_tvalid), .m_axis_tready(m_axis_tready),
        .saturated(saturated), .stalled(stalled));
    // Low phase bits are a diagnostic only; phase itself never drives the DAC.
    assign phase_status = {9'b0,frequency_ack,stalled,saturated,fine_valid,enable,measured_phase};
    assign frequency_status = fine_frequency;
endmodule
