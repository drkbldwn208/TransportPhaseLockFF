`timescale 1ns / 1ps

module transport_streamer_arm_tb;
    reg clk = 0, gpio_clk = 0, rst_n = 0;
    always #2.035 clk = !clk;
    always #5.1 gpio_clk = !gpio_clk;

    reg gpio_arm = 0, trigger = 0;
    wire start, active, gpio_done;
    reg [63:0] data = 0;
    reg valid = 0, last = 0;
    wire ready;
    wire [31:0] fcw;

    transport_streamer_arm gate (
        .clk(clk), .rst_n(rst_n), .gpio_clk(gpio_clk), .gpio_arm(gpio_arm),
        .trigger(trigger), .streamer_active(active), .start(start), .gpio_done(gpio_done)
    );

    // Use the same HLS AXI input register slice and state machine as DMA7.
    dwell_fcw_streamer_64 streamer (
        .ap_clk(clk), .ap_rst_n(rst_n), .start_r(start), .active_r(active),
        .fcw_out(fcw), .dwell_wait(), .s_axis_cmd_TDATA(data),
        .s_axis_cmd_TVALID(valid), .s_axis_cmd_TREADY(ready),
        .s_axis_cmd_TKEEP(8'hff), .s_axis_cmd_TSTRB(8'hff), .s_axis_cmd_TLAST(last)
    );

    task set_arm(input bit level);
        @(negedge gpio_clk);
        gpio_arm = level;
        repeat (5) @(negedge gpio_clk);
    endtask

    task pulse_trigger;
        @(negedge clk);
        trigger = 1;
        @(negedge clk);
        trigger = 0;
    endtask

    task send_word(input logic [31:0] word_fcw, raw_dwell, input bit terminal);
        @(negedge clk);
        data = {word_fcw, raw_dwell};
        valid = 1;
        last = terminal;
        do @(posedge clk); while (!ready);
        @(negedge clk);
        valid = 0;
        last = 0;
    endtask

    integer starts = 0, last_dwell_clocks = 0;
    always @(posedge clk) begin
        if (start) starts++;
        if (fcw == 42) begin
            last_dwell_clocks++;
            if (gpio_done || !active) $fatal(1, "DONE before terminal dwell finished");
        end
    end

    initial begin
        repeat (12) @(negedge clk);
        rst_n = 1;
        pulse_trigger();               // Operator triggers before queuing or arming.
        send_word(42, 120, 1);
        set_arm(1);
        if (starts || active || gpio_done) $fatal(1, "Early trigger was remembered");
        set_arm(0);                    // Disarm before the real shot.
        pulse_trigger();
        set_arm(1);
        if (starts || active) $fatal(1, "Cancelled arm still accepted a trigger");
        pulse_trigger();
        wait (fcw == 42);
        set_arm(0);                    // Neither a write nor a trigger interrupts playback.
        set_arm(1);
        pulse_trigger();
        wait (gpio_done);
        if (starts != 1 || active || last_dwell_clocks != 120)
            $fatal(1, "First shot: starts %0d, terminal clocks %0d", starts, last_dwell_clocks);
        pulse_trigger();               // Held-high or busy-time arm cannot repeat the shot.
        set_arm(0);
        if (starts != 1 || !gpio_done) $fatal(1, "DONE did not remain latched");
        set_arm(1);
        if (gpio_done) $fatal(1, "New arm did not clear DONE");
        pulse_trigger();               // Start a shot with no input data yet.
        repeat (30) @(negedge clk);
        if (!active || gpio_done) $fatal(1, "Input starvation completed a shot");
        send_word(17, 3, 0);
        repeat (30) @(negedge clk);
        if (fcw != 17 || !active || gpio_done) $fatal(1, "Mid-packet stall completed a shot");
        send_word(18, 0, 1);           // Shortest legal terminal dwell.
        wait (gpio_done);
        if (starts != 2 || active) $fatal(1, "Second shot did not complete");
        repeat (12) @(negedge gpio_clk);
        if (!gpio_done) $fatal(1, "DONE was a pulse");
        $display("PASS: one-shot arm, disarm, early and busy triggers, DMA starvation, final dwell, rearm");
        $finish;
    end

    initial #10000 $fatal(1, "Timed out");
endmodule
