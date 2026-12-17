`timescale 1ns / 1ps

// Transverse pump. GPIO17[1:0] selects PD, photon-only, external trim,
// or count-qualified trim. In both trim modes the PD loop owns the DAC.
// L17 starts the ramp. A separate debounced rising edge engages mode 2.
module servo_mux(
    input wire clk,
    input wire rst_n,
    input wire gpio_clk,
    input wire [31:0] gpio_sel,
    input wire [31:0] gpio_dur,
    input wire trigger,
    input wire engage_trigger,
    input wire stream_active,
    input wire manual_setpoint,
    input wire manual_enable,
    input wire [15:0] manual_command,
    input wire [15:0] nominal_request,
    input wire [15:0] dac_command_1,

    input wire [15:0] s_axis_tdata,
    input wire s_axis_tvalid,
    output wire s_axis_tready,

    output reg [15:0] dac_command_muxed,
    output wire photon_active,
    output wire [31:0] shot_config,
    output wire stream_start,
    output wire [15:0] pd_request
    );

    wire [31:0] config_sync, duration_sync;
    wire [17:0] manual_sync;
    gpio_word_cdc #(.WIDTH(32), .INITIAL_WORD(0)) sel_cdc (
        .gpio_clk(gpio_clk), .gpio_word(gpio_sel),
        .clk(clk), .pl_word(config_sync)
    );
    gpio_word_cdc #(.WIDTH(32), .INITIAL_WORD(100)) duration_cdc (
        .gpio_clk(gpio_clk), .gpio_word(gpio_dur),
        .clk(clk), .pl_word(duration_sync)
    );
    gpio_word_cdc #(.WIDTH(18), .INITIAL_WORD(0)) manual_cdc (
        .gpio_clk(gpio_clk), .gpio_word({manual_setpoint, manual_enable, manual_command}),
        .clk(clk), .pl_word(manual_sync)
    );

    wire manual_request = manual_sync[17];
    wire manual_dac = manual_sync[16];
    reg [31:0] remaining, latched_config;
    reg edge_seen;
    reg [15:0] held_value;

    wire in_window = remaining != 0;
    wire busy = in_window || stream_active;
    assign shot_config = busy ? latched_config : config_sync;
    wire [1:0] mode = shot_config[1:0];
    wire nested = mode[1];
    wire start_window = trigger && !busy && duration_sync != 0 &&
                        (mode == 1 || (nested && !manual_request));

    // A standalone photon shot never reads DMA6. Engagement cannot start DMA6.
    assign stream_start = (mode == 0 && trigger) || (nested && start_window);
    wire ramp_live = in_window && stream_active && !manual_request;
    wire valid_request = !nominal_request[15] && nominal_request != 0;
    wire trim_enabled = ramp_live && valid_request && !manual_dac &&
                        (mode == 3 || (mode == 2 && edge_seen));

    // In mode 3 the HLS core must see the bins before threshold crossing.
    assign photon_active = nested ? trim_enabled : (mode == 1 && in_window);
    assign s_axis_tready = 1'b1;

    always @(posedge clk) begin
        if (!rst_n) begin
            remaining <= 0;
            latched_config <= 0;
            edge_seen <= 0;
            held_value <= 0;
        end else begin
            if (!busy)
                latched_config <= config_sync;
            if (in_window)
                remaining <= remaining - 1'b1;
            else if (start_window)
                remaining <= duration_sync;

            if (!ramp_live)
                edge_seen <= 0;
            else if (mode == 2 && engage_trigger)
                edge_seen <= 1;

            if (!photon_active)
                held_value <= 0;
            else if (s_axis_tvalid)
                held_value <= s_axis_tdata;
        end
    end

    // The nominal request uses positive signed ADC codes. The photon trim
    // is signed. Widen first to prevent wraparound at either power limit.
    wire signed [17:0] sum = $signed({2'b00, nominal_request}) +
                             $signed({{2{held_value[15]}}, held_value});
    wire [15:0] bounded_request = sum <= 0 ? 16'd0 :
                                  sum > 32767 ? 16'd32767 : sum[15:0];
    assign pd_request = !nested ? nominal_request :
                        !ramp_live || !valid_request ? 16'd0 :
                        trim_enabled ? bounded_request : nominal_request;

    // Preserve the one DAC boundary register in the old disabled probe.
    // GPIO9 is the independent manual override, including the zero hold.
    always @(posedge clk) begin
        if (!rst_n)
            dac_command_muxed <= 0;
        else if (manual_dac)
            dac_command_muxed <= manual_sync[15:0];
        else if (mode == 1)
            dac_command_muxed <= in_window ? held_value : 16'd0;
        else
            dac_command_muxed <= dac_command_1;
    end
endmodule
