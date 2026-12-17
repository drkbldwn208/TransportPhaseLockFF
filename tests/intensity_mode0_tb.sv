`timescale 1ns/1ps
// A/B test of the PD-only transverse pump, from the DMA6 stream to RFDC s03.
// The measured optical plant is outside this test. Both loops receive identical
// synthetic I samples and run the real photodiode HLS RTL, including its AXI port.
module intensity_mode0_tb;
    bit clk, gpio_clk, rst_n;
    always #2.035 clk = !clk;
    always #5.000 gpio_clk = !gpio_clk;

    bit trigger, engage_trigger, valid, last;
    bit [31:0] data;
    wire start, active, ready, filtered_valid;
    wire [15:0] dma_request, nominal, corrected;
    bit [63:0] adc_i;
    wire [63:0] filtered_i;
    bit manual;
    bit [15:0] manual_code;

    dwell_fcw_streamer_32 dma6 (
        .ap_clk(clk), .ap_rst_n(rst_n), .start_r(start), .active_r(active),
        .s_axis_cmd_TDATA(data), .s_axis_cmd_TVALID(valid),
        .s_axis_cmd_TREADY(ready), .s_axis_cmd_TLAST(last),
        .s_axis_cmd_TKEEP(4'hf), .s_axis_cmd_TSTRB(4'hf), .fcw_out(dma_request));
    setpoint_switch request_source (
        .clk(clk), .rst_n(rst_n), .sw_toggle(1'b0), .gpio_setpoint(16'd0),
        .serial_setpoint(dma_request), .setpoint_out(nominal));
    intensity_rx_lowpass rx (
        .clk(clk), .rst_n(rst_n), .sample_valid(1'b1), .i_data(adc_i), .q_data(64'd0),
        .filtered_i(filtered_i), .filtered_valid(filtered_valid));

    bit [5:0] addr;
    bit [31:0] value;
    bit awvalid, wvalid;
    wire [1:0] awready, wready, bvalid;
    wire [1:0] bresp [0:1];
    wire [15:0] pd_dac [0:1], command [0:1];
    wire [127:0] rfdc [0:1];
    wire [1:0] rfdc_valid;
    for (genvar n = 0; n < 2; n++) begin : path
        fast_servo_controller pd (
            .ap_clk(clk), .ap_rst_n(rst_n), .adc_bus(filtered_i),
            .set_point(n == 0 ? nominal : corrected), .dac_out(pd_dac[n]),
            .s_axi_ctrl_AWADDR(addr), .s_axi_ctrl_AWVALID(awvalid),
            .s_axi_ctrl_AWREADY(awready[n]), .s_axi_ctrl_WDATA(value),
            .s_axi_ctrl_WSTRB(4'hf), .s_axi_ctrl_WVALID(wvalid),
            .s_axi_ctrl_WREADY(wready[n]), .s_axi_ctrl_BREADY(1'b1),
            .s_axi_ctrl_BVALID(bvalid[n]), .s_axi_ctrl_BRESP(bresp[n]),
            .s_axi_ctrl_ARVALID(1'b0), .s_axi_ctrl_ARADDR(6'd0), .s_axi_ctrl_RREADY(1'b1));
        sync_axis_power_mod output_bus (
            .clk(clk), .rst_n(rst_n), .sync_in(command[n]),
            .open_loop_toggle(1'b0), .open_loop_setpoint(manual_code),
            .m_axis_tdata(rfdc[n]), .m_axis_tvalid(rfdc_valid[n]));
    end

    // Previous path, with the calibrated PI and diagnostics disabled.
    wire [15:0] old_mux, old_linear;
    bit [15:0] photon_word;
    bit photon_valid;
    original_servo_mux previous (
        .clk(clk), .rst_n(rst_n), .gpio_clk(gpio_clk), .gpio_sel(1'b0),
        .gpio_dur(32'd4915200), .trigger(trigger), .dac_command_1(pd_dac[0]),
        .s_axis_tdata(photon_word), .s_axis_tvalid(photon_valid), .dac_command_muxed(old_mux));
    intensity_linearized linearized (
        .clk(clk), .rst_n(rst_n), .adc_bus(filtered_i), .adc_valid(filtered_valid),
        .shot_active(active), .control(32'd0), .reference_in(nominal),
        .legacy_command(old_mux), .write_address(32'd0), .write_data(32'd0),
        .command_out(old_linear));
    intensity_probe diagnostic (
        .clk(clk), .rst_n(rst_n), .adc_bus(filtered_i), .adc_rail_bus(adc_i),
        .adc_valid(filtered_valid), .dac_ready(1'b1), .manual_enable(manual),
        .manual_command(manual_code), .controller_command(old_linear), .command_out(command[0]),
        .control(32'd0), .frequency_word(32'd0), .amplitude_word(32'd0),
        .limits(32'h7fff0000), .m_axis_tready(1'b1));

    // GPIO9 and GPIO11 released. GPIO10/12 drive other blocks outside this path.
    wire photon_active;
    servo_mux replacement (
        .clk(clk), .rst_n(rst_n), .gpio_clk(gpio_clk), .gpio_sel(32'd0),
        .gpio_dur(32'd4915200), .trigger(trigger), .engage_trigger(engage_trigger),
        .stream_start(start), .stream_active(active), .manual_setpoint(1'b0),
        .manual_enable(manual), .manual_command(manual_code),
        .nominal_request(nominal), .pd_request(corrected), .dac_command_1(pd_dac[1]),
        .s_axis_tdata(photon_word), .s_axis_tvalid(photon_valid),
        .photon_active(photon_active), .dac_command_muxed(command[1]));

    task automatic pd_write(input [5:0] offset, input [31:0] word);
        @(negedge clk);
        addr = offset; value = word; awvalid = 1;
        do @(posedge clk); while (awready !== 2'b11);
        @(negedge clk);
        awvalid = 0; wvalid = 1;
        do @(posedge clk); while (wready !== 2'b11);
        @(negedge clk);
        wvalid = 0;
        do @(posedge clk); while (bvalid !== 2'b11);
        if ({bresp[0], bresp[1]} !== 4'd0) $fatal(1, "AXI write failed");
    endtask

    // GPIO9 crosses a handshake in the new mux. Only its settled value is
    // expected to match the asynchronous legacy manual override.
    task automatic manual_hold(input bit override_on, input [15:0] code);
        @(negedge gpio_clk);
        manual = override_on;
        manual_code = code;
        repeat (30) @(negedge gpio_clk);
        repeat (40) begin
            @(negedge clk);
            if (!active || pd_dac[1] == 0 || rfdc[0] !== rfdc[1] ||
                (manual && command[1] !== code) || (!manual && command[1] === 0))
                $fatal(1,"Incorrect settled manual path, expected override %b at %d", manual, code);
        end
    endtask

    task automatic send(input [15:0] request, input [15:0] dwell, input bit final_word);
        @(negedge clk);
        data = {request,dwell}; valid = 1; last = final_word;
        do @(posedge clk); while (!ready);
    endtask

    bit check;
    int cycles, at_rail, changes, shutdowns;
    logic [15:0] prior_command;
    always @(posedge clk) begin
        if (check) begin
            if (start !== trigger || photon_active !== 0)
                $fatal(1, "Mode 0 trigger or photon gating changed");
            if ($isunknown({nominal, pd_dac[0], rfdc[0]}) || corrected !== nominal ||
                pd_dac[1] !== pd_dac[0] || rfdc[0] !== rfdc[1] || rfdc_valid !== 2'b11)
                $fatal(1, "A/B mismatch cycle %d, request %d/%d, command %d/%d",
                       cycles, nominal, corrected, command[0], command[1]);
            if (command[0] !== prior_command) changes++;
            if (command[0] == 32767) at_rail++;
            cycles++;
        end
        prior_command <= command[0];
    end

    // Photon data and its separate trigger must never alter the ordinary ramp.
    always @(negedge clk) if (check) begin
        photon_word = $urandom;
        photon_valid = $urandom;
        engage_trigger = ($urandom_range(0,24) == 0);
        for (int lane = 0; lane < 4; lane++)
            adc_i[16*lane +: 16] = $urandom_range(0,2300);
    end

    initial begin
        repeat (20) @(negedge clk);
        rst_n = 1;
        repeat (60) @(negedge clk);
        pd_write(6'h18, -32'sd4);
        pd_write(6'h20, 0);
        pd_write(6'h28, -32'sd65536); // -0.25 in signed Q10.18
        pd_write(6'h30, -32'sd5243);  // -0.020000457763671875
        pd_write(6'h10, 1);
        repeat (20) @(negedge clk);
        if (path[0].pd.Kp !== -28'sd65536 || path[0].pd.Ki !== -28'sd5243 ||
            path[0].pd.adc_bias !== -16'sd4 || path[0].pd.dac_bias !== 0 ||
            path[0].pd.loop_en !== 1) $fatal(1, "PD gains or biases did not latch");
        check = 1;
        repeat (8) begin
            fork
                begin
                    repeat (10) @(negedge clk);
                    trigger = 1;
                    @(negedge clk); trigger = 0;
                end
                begin
                    for (int step = 0; step <= 20; step++)
                        send(step * 100, 19, 0);
                    send(2000, 300, 0);
                    send(32767, 200, 0);
                    send(0, 80, 0);
                    for (int i = 0; i < 25; i++)
                        send($urandom_range(0,3000), $urandom_range(0,63), 0);
                    send(1500, 80, 1); // Nonzero final word, followed by idle.
                    @(negedge clk); valid = 0; last = 0;
                end
            join
            wait (!active);
            repeat (32) @(negedge clk);
            if (corrected !== 0 || command[1] !== 0) $fatal(1, "Failed to shut off");
            shutdowns++;
        end
        if (at_rail == 0 || changes < 1000 || cycles < 10000) $fatal(1, "Insufficient coverage");
        check = 0;
        adc_i = 64'd0;
        send(2000, 1000, 1);
        @(negedge clk); valid = 0; last = 0; trigger = 1;
        @(negedge clk); trigger = 0;
        wait (active);
        manual_hold(1, 0);
        manual_hold(1, 1234);
        manual_hold(0, 0);
        wait (!active);
        repeat (32) @(negedge clk);
        if (rfdc[1] !== 0) $fatal(1,"Failed to shut off after override");
        $display("PASS settled GPIO9 manual zero, manual command and release during active ramp");
        $display("PASS mode 0: %d clocks, %d DAC changes, %d upper rail clocks, %d shutdowns",
                 cycles, changes, at_rail, shutdowns);
        $finish;
    end
    initial #500000 $fatal(1, "Timeout");
endmodule
