`timescale 1ns/1ps
// A scaled transport shot. Drive M17 through the real synchronizer, then check
// both DMA7 playback and every accepted phase word against the SAME start edge.
// Synthetic phase samples replace the analog plant, ADC, and CORDIC.
module transport_trigger_capture_tb;
    localparam int WORDS = 128;
    localparam int CENTER = -185685333; // -85 MHz, 1.96608 GS/s, measured orientation
    localparam int ERROR_LATENCY = 9;   // Comparator inputs to sampled PI input
    bit clk, gpio_clk, rst_n, pin, arm, internal_ref, unwrap;
    always #2.035 clk = !clk;
    always #5.000 gpio_clk = !gpio_clk;
    wire event_pulse, start, active, done;
    pmod_debounce_sync m17 (
        .clk(clk), .rst_n(rst_n), .async_pin(pin), .clear_latch(1'b0),
        .event_pulse(event_pulse), .debounced_level(), .event_latched());
    transport_streamer_arm gate (
        .clk(clk), .rst_n(rst_n), .gpio_clk(gpio_clk), .gpio_arm(arm),
        .trigger(event_pulse), .streamer_active(active), .start(start), .gpio_done(done));

    bit [63:0] data;
    bit valid, last;
    wire ready;
    wire [31:0] offset;
    dwell_fcw_streamer_64 dma7 (
        .ap_clk(clk), .ap_rst_n(rst_n), .start_r(start), .active_r(active),
        .fcw_out(offset), .dwell_wait(), .s_axis_cmd_TDATA(data),
        .s_axis_cmd_TVALID(valid), .s_axis_cmd_TREADY(ready),
        .s_axis_cmd_TKEEP(8'hff), .s_axis_cmd_TSTRB(8'hff), .s_axis_cmd_TLAST(last));
    wire [255:0] nco_phase;
    wire [95:0] ref_phase, internal_phase;
    PhaseAccumulator_Wrapper oscillator (
        .clk(clk), .rst_n(rst_n), .center_freq_word(CENTER), .fcw_in(offset),
        .active_in(active), .pi_control_in(256'd0), .phase_out(nco_phase),
        .perturb_in_tdata(256'd0), .perturb_in_tvalid(1'b0), .perturb_in_tready());
    phaseTruncateExtendWrapper truncate (.din(nco_phase), .dout(internal_phase));
    logic [95:0] ext_phase, beat_phase;
    phase_mux select_reference (
        .clk(clk), .gpio_clk(gpio_clk), .gpio_sel(internal_ref),
        .ref_phase(ext_phase), .fpga_phase(internal_phase), .phase_out(ref_phase));
    wire [159:0] error;
    ErrorSignal_Wrapper detector (
        .clk(clk), .rst_n(rst_n), .phase_1_in(ref_phase), .phase_2_in(beat_phase),
        .unwrap_en(unwrap), .perturb_in_tdata(160'd0), .perturb_in_tvalid(1'b0),
        .perturb_in_tready(), .error_signal_out(error), .raw_error_out_tdata(),
        .raw_error_out_tvalid(), .raw_error_out_tready(1'b1),
        .summed_error_out_tdata(), .summed_error_out_tvalid(), .summed_error_out_tready(1'b1));

    bit [31:0] control;
    wire [31:0] status;
    wire signed [31:0] sample;
    wire send, tlast;
    wire [3:0] keep;
    transport_phase_capture recorder (
        .clk(clk), .rst_n(rst_n), .trigger(start), .error_in(error),
        .control(control), .status(status), .m_axis_tdata(sample), .m_axis_tkeep(keep),
        .m_axis_tvalid(send), .m_axis_tready(1'b1), .m_axis_tlast(tlast));

    // 45 degrees static, or a frequency chirp producing two signed phase turns
    // over the record. The offset is in 1/1024 beat turns and spans the wraps.
    int chirp, n = -1, starts, transfers;
    function automatic int residual(input int tick, lane);
        int i;
        i = (tick < 0) ? 0 : tick*8 + lane;
        return 128 + chirp * ((i*i) / 524288);
    endfunction
    bit [31:0] external_nco;
    logic [9:0] ref_code, beat_code;
    always @(negedge clk) begin
        for (int j = 0; j < 8; j++) begin
            external_nco = external_nco + CENTER;
            ext_phase[12*j +: 12] = $signed(external_nco[31:22]);
            ref_code = internal_ref ? nco_phase[32*j+22 +: 10] : external_nco[31:22];
            beat_code = 2*ref_code - residual(start ? 0 : n+1, j);
            beat_phase[12*j +: 12] = $signed(beat_code);
        end
    end

    // Direct convolution of the intended unwrapped phase. No CIC state or
    // trigger timing is read from the capture module to generate this answer.
    int h [0:93], received, tick, first_high, high_samples;
    bit recording, monitor, saw_detuning;
    longint expected;
    always @(posedge clk) begin
        tick++;
        if (pin) high_samples++;
        else high_samples = 0;
        if (high_samples == 1) first_high = tick;
        if (start) begin
            if (!monitor || !pin || tick-first_high != 7 || !event_pulse)
                $fatal(1, "Trigger occurred off the debounced M17 rising edge");
            starts++;
            n = 0;
            received = 0;
        end else if (n >= 0) n++;
        if (active && offset == 32'd3978200) saw_detuning = 1;
        if (monitor && n >= 0 && n < 32*WORDS + 100) begin
            for (int lane = 0; lane < 8; lane++)
                if ($signed(error[20*lane +: 20]) !== residual(n-ERROR_LATENCY,lane))
                    $fatal(1, "Phase mismatch tick %d lane %d got %d expected %d", n, lane,
                           $signed(error[20*lane +: 20]), residual(n-ERROR_LATENCY,lane));
        end
        if (send) begin
            if (!monitor || !recording || n != 104+32*received)
                $fatal(1, "DMA word %d at unexpected trigger offset %d", received, n);
            expected = 0;
            for (int t = 0; t < 94; t++)
                for (int lane = 0; lane < 8; lane++)
                    expected += h[t] * residual(32*received+t-ERROR_LATENCY,lane);
            expected = expected >>> 6;
            if (sample !== expected[31:0] || keep !== 4'hf || tlast !== (received == WORDS-1))
                $fatal(1, "DMA phase mismatch at %d: got %d expected %d", received, sample, expected);
            received++;
            transfers++;
        end
    end

    task automatic set_arm(input bit enable);
        @(negedge gpio_clk); arm = enable;
        repeat (8) @(negedge gpio_clk);
    endtask
    task automatic level(input bit high, input int clocks);
        @(negedge clk); pin = high;
        repeat (clocks) @(posedge clk);
    endtask
    task automatic ramp;
        // Compress the ramp in time, 85 -> 83.18 -> 85 MHz in 17 dwells.
        int df;
        for (int i = 0; i <= 16; i++) begin
            @(negedge clk);
            df = (i <= 8 ? i : 16-i) * 497275;
            data = {df, i == 16 ? 32'd256 : 32'd255};
            valid = 1;
            last = i == 16;
            do @(posedge clk); while (!ready);
        end
        @(negedge clk); valid = 0; last = 0;
    endtask
    task automatic shot(input bit capture, input int direction);
        int starts_before;
        set_arm(0);
        @(negedge clk); control = 0; unwrap = 0;
        n = -1;
        chirp = direction;
        internal_ref = direction != 0;
        recording = capture;
        saw_detuning = 0;
        starts_before = starts;
        repeat (80) @(negedge clk);
        unwrap = 1;
        if (capture) control = (WORDS << 8) | 1;
        level(1,20);       // Valid M17 edge before transport ARM.
        set_arm(1);        // Arming while high must not play the ramp.
        level(0,20);       // Falling edge.
        level(1,2);        // Too short to pass the PMOD debounce.
        level(0,24);
        if (starts != starts_before || active || done || (capture && status !== 1))
            $fatal(1,"Premature transport or capture");
        monitor = 1;
        fork
            ramp();
            begin
                level(1,36); level(0,24);
                level(1,40); level(0,24); // Rising edge during play is ignored.
            end
        join
        wait(done);
        level(1,24); level(0,24); // A held arm cannot replay.
        monitor = 0;
        if (starts != starts_before + 1 || !saw_detuning || active)
            $fatal(1,"Transport did not play exactly once");
        if (capture && (received != WORDS || status !== ((WORDS << 8) | 4)))
            $fatal(1,"Capture did not complete correctly: %h", status);
        if (!capture && (received || status[1:0]))
            $fatal(1,"Disabled capture ran");
        $display("Shot %d, residual chirp sign %d, capture %d, words %d",starts,direction,capture,received);
    endtask

    initial begin
        for (int i = 0; i < 94; i++) h[i] = 0;
        for (int i = 0; i < 32; i++)
            for (int j = 0; j < 32; j++)
                for (int k = 0; k < 32; k++) h[i+j+k]++;
        repeat (16) @(negedge clk); rst_n = 1;
        shot(1,0);
        shot(0,1);
        shot(1,1);
        shot(1,-1);
        $display("PASS transport trigger, %d starts and %d signed phase words", starts, transfers);
        $finish;
    end
    initial #200000 $fatal(1,"Timeout");
endmodule
