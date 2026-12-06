`timescale 1ns / 1ps
// Frequency-only acquisition and optional direct-piezo voltage control.
// Frequency codes: 0.457763671875 Hz. DAC codes: signed 16 bit.
module laser_pll_acquisition (
    input wire clk, rst_n, ready,
    input wire [31:0] acquisition_control, test_dc, control, slope_gain,
    input wire [47:0] reference_frequency,
    input wire [9:0] fft_bin,
    input wire fft_valid,
    input wire signed [31:0] fine_frequency,
    input wire fine_valid,
    input wire [31:0] scan_range, scan_rate, scan_control, gain_control,
    input wire [31:0] direct_gain, direct_limits, direct_slew,
    input wire signed [15:0] applied_code,
    input wire filter_enabled,
    output wire signed [15:0] dac_target,
    output wire output_valid, output_saturated,
    output wire [31:0] acquisition_status,
    output wire [31:0] scan_status,
    output wire direct_mode
);
    // 0 neutral; 1 FFT/fine auto; 2 fine frequency; 4 voltage scan; 5 DC;
    // 6 direct integral frequency servo; 7 hold actual voltage. Mode 3 removed.
    wire [2:0] request = acquisition_control[2:0];
    wire supported = !acquisition_control[3] && request!=3 && !(request>=4 && filter_enabled);
    wire [2:0] active_mode;
    wire [2:0] working_request = supported ? request : active_mode;
    assign direct_mode = active_mode>=4;
    wire scan_voltage = working_request>=4 || active_mode>=4;
    reg scan_domain;
    always @(posedge clk) begin
        if (!rst_n) scan_domain<=0;
        else scan_domain<=scan_voltage;
    end
    // Never reinterpret a saved Q16 voltage scan position as frequency codes.
    // Direct hold/integral modes retain position but stop the voltage scan.
    wire scan_rst_n=rst_n && scan_domain==scan_voltage;
    wire [31:0] effective_scan_control=scan_voltage && working_request!=4 ?
        {scan_control[31:1],1'b0} : scan_control;
    wire tick, scan_moving, scan_fault;
    wire signed [31:0] scan_offset;
    laser_pll_scan scan (.clk(clk), .rst_n(scan_rst_n), .control(effective_scan_control),
        .range_word(scan_range), .rate_word(scan_rate), .voltage_mode(scan_voltage),
        .tick(tick), .offset_word(scan_offset), .moving(scan_moving), .fault(scan_fault));
    assign scan_status=scan_offset;
    wire scan_bad = scan_fault && (effective_scan_control[0] || effective_scan_control[2]);

    // Real-signal FFT reports |alias|. Select the same signed image as the
    // coherent DDS, preserving physical ref-minus-beat sign in even zones.
    wire [47:0] fft_frequency={fft_bin,38'b0};
    wire [47:0] signed_fft_frequency=reference_frequency[47] ? -fft_frequency : fft_frequency;
    wire [47:0] coarse_difference=reference_frequency-signed_fft_frequency;
    reg signed [31:0] coarse_frequency;
    reg coarse_valid;
    reg signed [32:0] coarse_sum, fine_sum;
    reg coarse_sum_valid, fine_sum_valid;
    wire signed [31:0] frequency_scan = scan_voltage || !scan_rst_n ? 32'sd0 : scan_offset;
    always @(posedge clk) begin
        if (!rst_n) begin
            coarse_frequency<=0; coarse_valid<=0; coarse_sum<=0; fine_sum<=0;
            coarse_sum_valid<=0; fine_sum_valid<=0;
        end else begin
            coarse_frequency <= $signed(coarse_difference) >>> 16;
            coarse_valid <= fft_valid;
            coarse_sum <= $signed(coarse_frequency)+$signed({frequency_scan[31],frequency_scan});
            fine_sum <= $signed(fine_frequency)+$signed({frequency_scan[31],frequency_scan});
            coarse_sum_valid<=coarse_valid && fft_valid && !scan_bad;
            fine_sum_valid<=fine_valid && !scan_bad;
        end
    end
    // Saturate wide acquisition errors; arithmetic overflow must not reverse
    // the correction polarity at the edge of the first Nyquist interval.
    wire signed [31:0] coarse_word=coarse_sum>33'sd2147483647 ? 32'sh7fffffff :
        coarse_sum < -33'sd2147483648 ? 32'sh80000000 : coarse_sum[31:0];
    wire signed [31:0] fine_word=fine_sum>33'sd2147483647 ? 32'sh7fffffff :
        fine_sum < -33'sd2147483648 ? 32'sh80000000 : fine_sum[31:0];
    wire signed [15:0] coarse_code, fine_code, coarse_faded, fine_faded;
    wire coarse_code_valid, fine_code_valid, coarse_clip, fine_clip;
    wire coarse_fade_valid, fine_fade_valid, coarse_fade_clip, fine_fade_clip;
    wire gain_ramping;
    laser_pll_frequency_scale coarse_scale (.clk(clk),.rst_n(rst_n),
        .frequency_word(coarse_word),.valid(coarse_sum_valid),.gain_word(slope_gain),
        .invert(control[2]),.dac_code(coarse_code),.output_valid(coarse_code_valid),.saturated(coarse_clip));
    laser_pll_frequency_scale fine_scale (.clk(clk),.rst_n(rst_n),
        .frequency_word(fine_word),.valid(fine_sum_valid),.gain_word(slope_gain),
        .invert(control[2]),.dac_code(fine_code),.output_valid(fine_code_valid),.saturated(fine_clip));
    laser_pll_output_gain coarse_gain (.clk(clk),.rst_n(rst_n),.input_code(coarse_code),
        .input_valid(coarse_code_valid),.input_saturated(coarse_clip),.control(gain_control),
        .output_code(coarse_faded),.output_valid(coarse_fade_valid),.output_saturated(coarse_fade_clip),.ramping(gain_ramping));
    laser_pll_output_gain fine_gain (.clk(clk),.rst_n(rst_n),.input_code(fine_code),
        .input_valid(fine_code_valid),.input_saturated(fine_clip),.control(gain_control),
        .output_code(fine_faded),.output_valid(fine_fade_valid),.output_saturated(fine_fade_clip),.ramping());

    // FFT cannot define an exact zero between bins. Use the fine discriminator
    // near lock in BOTH coarse acquisition and direct integral modes.
    // 60/80 MHz hysteresis leaves margin inside the tested +/-100 MHz DDC band.
    reg use_coarse, previous_coarse;
    always @(posedge clk) begin
        if (!rst_n) begin use_coarse<=1; previous_coarse<=1; end
        else begin
            previous_coarse<=use_coarse;
            if (coarse_valid && fft_valid) begin
                if (coarse_frequency > 32'sd174762667 || coarse_frequency < -32'sd174762667)
                    use_coarse<=1;
                else if (fine_fade_valid && coarse_frequency < 32'sd131072000 && coarse_frequency > -32'sd131072000)
                    use_coarse<=0;
            end
        end
    end
    wire source_changed=(previous_coarse!=use_coarse) && active_mode==1;
    wire signed [15:0] auto_code=use_coarse ? coarse_faded : fine_faded;
    wire auto_valid=use_coarse ? coarse_fade_valid && fft_valid : fine_fade_valid && fine_valid;
    wire auto_clip=use_coarse ? coarse_fade_clip : fine_fade_clip;
    wire signed [15:0] integral_error=use_coarse ? coarse_code : fine_code;
    wire integral_valid=use_coarse ? coarse_code_valid && fft_valid : fine_code_valid && fine_valid;
    wire signed [15:0] lower_limit=direct_limits[15:0], upper_limit=direct_limits[31:16];
    wire limits_valid=lower_limit<upper_limit;
    wire signed [16:0] scanned_voltage=$signed(test_dc[15:0]) + $signed(scan_offset[31:16]);
    wire voltage_clip=scanned_voltage>upper_limit || scanned_voltage<lower_limit;
    wire signed [15:0] voltage_target=scanned_voltage>upper_limit ? upper_limit :
                                     scanned_voltage<lower_limit ? lower_limit : scanned_voltage[15:0];
    reg signed [15:0] held_voltage, integral_initial;
    reg [2:0] previous_request;
    reg integral_arm, integral_ready;
    wire signed [15:0] integral_target;
    wire integral_clip, integral_configured;
    always @(posedge clk) begin
        if (!rst_n) begin
            held_voltage<=0; integral_initial<=0; previous_request<=0; integral_arm<=0; integral_ready<=0;
        end else begin
            previous_request<=working_request;
            integral_arm<=working_request==6;
            integral_ready<=integral_arm && working_request==6;
            if (working_request!=previous_request) begin
                if (working_request==7) held_voltage<=applied_code;
                if (working_request==6) integral_initial<=direct_mode ? applied_code : test_dc[15:0];
            end
        end
    end
    laser_pll_direct_frequency integrator (.clk(clk),.rst_n(rst_n),.tick(tick),.arm(integral_arm),
        .error_code(integral_error),.error_valid(integral_valid && ready),.initial_code(integral_initial),
        .gain_word(direct_gain),.limits_word(direct_limits),.slew_word(direct_slew),
        .output_code(integral_target),.saturated(integral_clip),.configured(integral_configured));

    reg signed [15:0] active_target, requested_target;
    reg active_valid, requested_valid, active_saturated;
    always @* begin
        active_target=0; active_valid=1; active_saturated=0;
        case (active_mode)
            1: begin active_target=auto_code; active_valid=auto_valid; active_saturated=auto_clip; end
            2: begin active_target=fine_faded; active_valid=fine_fade_valid && fine_valid; active_saturated=fine_fade_clip; end
            4: begin active_target=voltage_target; active_valid=limits_valid && !scan_bad; active_saturated=voltage_clip; end
            5: active_target=test_dc[15:0];
            6: begin active_target=integral_target; active_valid=integral_configured; active_saturated=integral_clip; end
            7: active_target=held_voltage;
        endcase
        requested_target=0; requested_valid=supported;
        case (request)
            1: begin requested_target=auto_code; requested_valid=supported && auto_valid; end
            2: begin requested_target=fine_faded; requested_valid=supported && fine_fade_valid && fine_valid; end
            4: begin requested_target=voltage_target; requested_valid=supported && limits_valid && !scan_bad && scan_rst_n; end
            5: requested_target=test_dc[15:0];
            6: begin requested_target=integral_target; requested_valid=supported && integral_configured && integral_ready && previous_request==6; end
            7: begin requested_target=held_voltage; requested_valid=supported && previous_request==7; end
        endcase
    end
    wire transitioning;
    laser_pll_handoff handoff (.clk(clk),.rst_n(rst_n),.ready(ready),.requested_mode(request),
        .request_allowed(supported),.ramp_interval_log2(acquisition_control[8:4]),
        .requested_target(requested_target),.requested_valid(requested_valid),
        .active_target(active_target),.active_valid(active_valid),.active_saturated(active_saturated),
        .direct_limits(direct_limits),
        .source_changed(source_changed),.active_mode(active_mode),.dac_target(dac_target),
        .target_valid(output_valid),.target_saturated(output_saturated),.transitioning(transitioning));
    wire invalid = !supported || !active_valid || (active_mode==6 && !integral_valid);
    assign acquisition_status={dac_target,2'b0,((active_mode==1 || active_mode==6) && use_coarse),
        gain_ramping,scan_moving,output_saturated,invalid,output_valid,fft_valid,fine_valid,
        (request!=active_mode),transitioning,1'b0,active_mode};
endmodule
