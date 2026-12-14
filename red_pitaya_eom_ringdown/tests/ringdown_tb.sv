`timescale 1ns / 1ps

module ringdown_tb;
    reg clk = 0;
    always #4 clk = !clk;
    reg rst_n = 0, arm = 0, ready = 1;
    reg [1:0] mode = 0;
    reg [31:0] fcw, pre, on_samples, length;
    reg [12:0] amplitude;
    reg [31:0] adc_data = {16'sd1546, -16'sd223};
    wire [31:0] dac_data, data, status;
    wire [3:0] keep, eq_status;
    wire valid, last;
    eom_ringdown dut (
        .clk(clk), .rst_n(rst_n), .arm(arm), .fcw(fcw), .amplitude(amplitude),
        .pre_samples(pre), .burst_samples(on_samples), .total_samples(length),
        .adc_data(adc_data), .dac_data(dac_data), .status(status),
        .mode(mode), .eq_status(eq_status),
        .m_axis_tdata(data), .m_axis_tkeep(keep), .m_axis_tvalid(valid),
        .m_axis_tlast(last), .m_axis_tready(ready)
    );

    // Give the previously built FRA the exact same physical input history.
    // Its feedback DAC must match on every tick, including burst and DMA stalls.
    wire [31:0] fra_dac_data;
    wire [3:0] fra_eq_status;
    eom_loop_fra original_fra (
        .clk(clk), .rst_n(rst_n), .mode(mode), .fcw(32'd0),
        .amplitude(13'd0), .arm(1'b0), .sample_count(32'd0),
        .adc_data(adc_data), .dac_data(fra_dac_data), .eq_status(fra_eq_status),
        .m_axis_tready(1'b1)
    );
    reg [15:0] in1_delay [0:10];
    reg [1:0] previous_mode = 0;
    integer i, filter_corrections = 0;

    integer clocks = 0, accepted, first_word, pre_expected, on_expected, total_expected;
    integer fcw_expected, peak_expected, tone_index, tone_value, magnitude;
    reg [31:0] phase_ref;
    real wave;
    reg check_duration = 0, check_channels = 1;
    reg stalled = 0, stalled_last;
    reg [31:0] stalled_data;

    always @(posedge clk) begin
        clocks = clocks + 1;
        for (i=10; i>0; i=i-1)
            in1_delay[i] = in1_delay[i-1];
        in1_delay[0] = adc_data[15:0];
        if (arm && rst_n) begin
            if (stalled && (!valid || last !== stalled_last || data !== stalled_data))
                $fatal(1,"Stalled AXIS output changed");
            if (valid && ready) begin
                if (keep !== 4'hf || last !== (accepted == total_expected - 1))
                    $fatal(1,"Packet length/TKEEP error at word %d", accepted);
                if (check_channels && data !== {16'sd1546, -16'sd223})
                    $fatal(1,"CIC calibration or ADC lane order wrong: %h", data);
                accepted = accepted + 1;
            end
            stalled = valid && !ready;
            stalled_data = data;
            stalled_last = last;
        end else
            stalled = 0;
        #1;
        if (status[31:5] !== (32'h52440200 >> 5))
            $fatal(1,"Wrong ringdown hardware ID");
        if (dac_data[15:0] !== fra_dac_data[15:0] || eq_status !== fra_eq_status)
            $fatal(1,"OUT1 or equalizer flags differ from loop FRA at tick %d", clocks);
        if (!rst_n && dac_data !== 0)
            $fatal(1,"Reset did not mute both outputs");
        if (mode==1 && previous_mode==1 && dac_data[15:0] !== in1_delay[10])
            $fatal(1,"Wrong polarity or delay for IN1 -> OUT1 bypass");
        if (mode==2 && previous_mode==2 && dac_data[15:0] != in1_delay[10])
            filter_corrections = filter_corrections + 1;
        previous_mode = mode;
        if (arm && valid && first_word < 0)
            first_word = clocks;
        tone_value = 0;
        if (arm && first_word >= 0 && check_duration) begin
            // The first recorded word sets time zero. DDS ROM -> multiply ->
            // DAC register takes three clocks from the sample-aligned gate.
            tone_index = clocks - first_word - 8*pre_expected - 3;
            if (tone_index >= 0 && tone_index < 8*on_expected) begin
                phase_ref = tone_index * fcw_expected;
                wave = $sin(6.283185307179586 * phase_ref[31:20] / 4096.0);
                magnitude = $rtoi(8192.0 * (wave < 0 ? -wave : wave) + 0.5);
                tone_value = (magnitude * peak_expected + 4096) >> 13;
                if (wave < 0) tone_value = -tone_value;
            end
        end
        if ((!arm || check_duration) && $signed(dac_data[31:16]) !== tone_value)
            $fatal(1,"Burst timing/phase at tick %d: OUT2 %d ref %d",
                   clocks,$signed(dac_data[31:16]),tone_value);
    end

    task begin_shot(input integer npre, input integer non, input integer npost);
        begin
            @(negedge clk);
            pre = npre; on_samples = non; length = npre + non + npost;
            fcw = 32'h057a_786d; amplitude = 13'd3179;
            pre_expected = npre; on_expected = non; total_expected = length;
            fcw_expected = fcw; peak_expected = amplitude;
            accepted = 0; first_word = -1; arm = 1; check_duration = 1;
        end
    endtask

    task end_shot(input [4:0] flags);
        begin
            wait(status[0]); @(negedge clk);
            if (accepted != total_expected || status[4:0] !== flags)
                $fatal(1,"Frame size/status error: %d/%d %h",accepted,total_expected,status);
            repeat(32) @(negedge clk);
            if (valid || status[4:0] !== flags)
                $fatal(1,"Holding ARM restarted a completed frame");
            arm = 0;
            @(negedge clk);
            if (status[4:0] !== 0)
                $fatal(1,"Disarm did not clear flags");
        end
    endtask

    integer tick;
    initial begin
        repeat(5) @(negedge clk);
        rst_n = 1;
        // Both converter inputs occupy the full signed lane; distinct waveforms
        // expose channel swaps, sign errors and changes to the dry-path latency.
        for (tick=0; tick<600; tick=tick+1) begin
            @(negedge clk);
            mode = tick < 300 ? 1 : 2;
            adc_data[15:0] = (tick*113 % 5600)-2800;
            adc_data[31:16] = 1400-(tick*47 % 2500);
        end
        if (filter_corrections == 0) $fatal(1,"Filter response equals dry path");
        mode = 1;
        adc_data = {16'sd1546,-16'sd223};
        repeat(65) @(negedge clk);
        begin_shot(11,37,29);
        // Change all input words live. Physical shot must use the latched copy.
        repeat(9) @(negedge clk);
        pre = 0; on_samples = 2; length = 10; amplitude = 3; fcw = -1;
        mode = 2;  // Changing OUT1 must leave the OUT2 burst and raw ADCs alone.
        // Short stalls are absorbed by the output holding register.
        repeat(60) begin
            ready = 0; repeat(2) @(negedge clk);
            ready = 1; repeat(5) @(negedge clk);
        end
        end_shot(5'b00001);

        repeat(3) @(negedge clk);
        begin_shot(0,31,13);
        // Long backpressure loses ADC samples but preserves DAC burst timing.
        wait(valid); @(negedge clk); ready = 0;
        repeat(39) @(negedge clk); ready = 1;
        end_shot(5'b00101);

        begin_shot(3,0,21);
        end_shot(5'b00001);
        begin_shot(0,0,0);
        end_shot(5'b00001);

        begin_shot(4,29,10);
        wait(first_word >= 0); repeat(60) @(negedge clk);
        arm = 0; @(negedge clk);
        if (valid || dac_data[31:16] !== 0 || status[4:0] !== 0)
            $fatal(1,"Abort did not mute OUT2 and clear the recorder");
        if ($signed(dac_data[15:0]) == 0)
            $fatal(1,"Disarm unexpectedly muted OUT1");
        begin_shot(3,7,12);
        check_channels = 0;
        repeat(5) @(negedge clk);
        adc_data = {16'sd8191,-16'sd8192};
        end_shot(5'b11001);
        $display("PASS: loop FRA OUT1 bit equivalence, 10-clock bypass, filter, phase-reset OUT2, signed CIC pairs, shot timing, stalls, overflow, rails, abort/rearm");
        $finish;
    end
    initial begin
        #100000;
        $fatal(1,"Timed out waiting for packet");
    end
endmodule
