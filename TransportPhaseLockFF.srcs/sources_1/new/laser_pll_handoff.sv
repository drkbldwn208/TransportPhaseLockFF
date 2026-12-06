`timescale 1ns / 1ps
// Preserve the DAC code at a mode/source change, then remove the temporary
// offset one code at a time. At steady state no offset or low-pass remains.
module laser_pll_handoff (
    input wire clk, rst_n, ready,
    input wire [2:0] requested_mode,
    input wire request_allowed,
    input wire [4:0] ramp_interval_log2,
    input wire signed [15:0] requested_target,
    input wire requested_valid,
    input wire signed [15:0] active_target,
    input wire active_valid, active_saturated, source_changed,
    input wire [31:0] direct_limits,
    output reg [2:0] active_mode,
    output reg signed [15:0] dac_target,
    output reg target_valid, target_saturated,
    output wire transitioning
);
    reg signed [17:0] tracking_offset;
    reg [19:0] ramp_count;
    reg previous_valid;
    reg source_pending;
    wire [4:0] interval = ramp_interval_log2 > 20 ? 20 : ramp_interval_log2;
    wire [19:0] ramp_mask = (21'd1 << interval)-1'b1;
    wire change = requested_mode != active_mode && request_allowed && requested_valid;
    // Invalid external-error data aims at zero: holding a nonzero error would
    // continue driving the Matisse's internal integrator. Recovery also ramps.
    wire signed [15:0] live_target = active_valid ? active_target : 16'sd0;
    wire signed [17:0] corrected = $signed({{2{live_target[15]}},live_target}) + tracking_offset;
    wire signed [15:0] lower=direct_limits[15:0], upper=direct_limits[31:16];
    wire bounded_mode=active_mode==4 || active_mode==6;
    wire bounded_request=requested_mode==4 || requested_mode==6;
    wire signed [17:0] low_bound=bounded_mode ? {{2{lower[15]}},lower} : -18'sd32768;
    wire signed [17:0] high_bound=bounded_mode ? {{2{upper[15]}},upper} : 18'sd32767;
    wire signed [15:0] preserved_code=bounded_request && dac_target<lower ? lower :
        bounded_request && dac_target>upper ? upper : dac_target;
    assign transitioning = tracking_offset != 0;
    always @(posedge clk) begin
        if (!rst_n) begin
            active_mode<=0; dac_target<=0; target_valid<=0; target_saturated<=0;
            tracking_offset<=0; ramp_count<=0; previous_valid<=1; source_pending<=0;
        end else begin
            if (source_changed) source_pending<=1;
            if (ready) begin
                target_valid<=1;
                previous_valid<=active_valid;
                if (change) begin
                    active_mode<=requested_mode;
                    // Bounds take priority if entry starts outside the newly
                    // selected voltage range. Otherwise preserve continuity.
                    dac_target<=preserved_code;
                    tracking_offset <= $signed({{2{preserved_code[15]}},preserved_code}) -
                                       $signed({{2{requested_target[15]}},requested_target});
                    previous_valid<=requested_valid;
                    target_saturated<=preserved_code!=dac_target; ramp_count<=0; source_pending<=0;
                end else if (source_changed || source_pending || previous_valid != active_valid) begin
                    tracking_offset <= $signed({{2{dac_target[15]}},dac_target}) -
                                       $signed({{2{live_target[15]}},live_target});
                    target_saturated<=0; ramp_count<=0; source_pending<=0;
                end else begin
                    // Clamp AFTER applying the handoff offset. Limiting only
                    // the scan/integrator target does not bound the sum.
                    target_saturated<=active_saturated || corrected>high_bound || corrected<low_bound;
                    dac_target<=corrected>high_bound ? high_bound[15:0] :
                                corrected<low_bound ? low_bound[15:0] : corrected[15:0];
                    ramp_count<=(ramp_count+1'b1) & ramp_mask;
                    if (ramp_count==ramp_mask) begin
                        if (tracking_offset>0) tracking_offset<=tracking_offset-1'b1;
                        else if (tracking_offset<0) tracking_offset<=tracking_offset+1'b1;
                    end
                end
            end
        end
    end
endmodule
