`timescale 1ns / 1ps

module transport_phase_capture_tb;
    reg clk = 0, rst_n = 0, trigger = 0, ready = 1;
    always #2.035 clk = !clk;
    reg [159:0] lanes = 0;
    reg [31:0] control = 0;
    wire [31:0] status;
    wire signed [31:0] data;
    wire [3:0] keep;
    wire valid, last;

    transport_phase_capture dut (
        .clk(clk), .rst_n(rst_n), .trigger(trigger), .error_in(lanes),
        .control(control), .status(status), .m_axis_tdata(data),
        .m_axis_tkeep(keep), .m_axis_tvalid(valid), .m_axis_tlast(last),
        .m_axis_tready(ready)
    );

    task tick;
        @(posedge clk);
        #0.1;
    endtask

    // Independent direct FIR reference. h[t] is the number of ordered triples
    // of integers in [0,31] whose sum is t. Its support is exactly 94 clocks.
    integer h [0:93];
    longint input_sum [0:93];
    longint expected [0:3839];
    localparam real PI = 3.141592653589793;
    localparam real FABRIC_HZ = 245760000.0;
    task run_shot(input integer count, input integer pattern, input real tone_hz);
        integer n, lane, t, received, fd;
        longint value, sum, phase_code;
        real rms_rad, theory_rad, x, tolerance, t_s;
        control = 0;
        tick();
        lanes = {8{20'h98765}};  // Nonzero pretrigger offset must not leak in.
        control = (count << 8) | 1;
        repeat (57) tick();
        if (status != 1 || valid) $fatal(1, "Didn't arm or sent data early");
        received = 0;
        rms_rad = 0;
        if (pattern == 5) fd = $fopen("phase_words.txt", "w");
        for (n = 0; n < 32*count + 150 && !status[2]; n++) begin
            trigger = n == 0;
            ready = (n % 13) > 4;  // Short FIFO stalls must not corrupt samples.
            sum = 0;
            for (lane = 0; lane < 8; lane++) begin
                case (pattern)
                    0: lanes[20*lane +: 20] = 20'h80000;
                    1: lanes[20*lane +: 20] = 20'h7ffff;
                    2: lanes[20*lane +: 20] = $urandom;
                    3: lanes[20*lane +: 20] = (n == 0 || n == 93) && lane == 6 ? 20'd128 : 0;
                    4: lanes[20*lane +: 20] = $rtoi(16384.0 * $cos(
                           2.0 * PI * tone_hz * (n + lane/8.0) / FABRIC_HZ));
                    5: begin
                        // One turn offset, 2 kHz and 300 kHz residuals.
                        t_s = (n + lane/8.0) / FABRIC_HZ;
                        lanes[20*lane +: 20] = $rtoi(1024.5 +
                            30.0*$cos(2.0*PI*2000.0*t_s) +
                            18.0*$cos(2.0*PI*300000.0*t_s));
                    end
                endcase
                phase_code = $signed(lanes[20*lane +: 20]);
                sum = sum + phase_code;
            end
            input_sum[n % 94] = sum;
            if (n >= 93 && (n-93) % 32 == 0 && (n-93)/32 < count) begin
                value = 0;
                for (t = 0; t < 94; t++)
                    value = value + input_sum[(n-t) % 94] * h[t];
                expected[(n-93)/32] = value >>> 6;
            end
            if (valid && ready) begin
                if (n < 104 + 32*received || data !== expected[received][31:0])
                    $fatal(1, "FIR mismatch, output %d, got %d expected %d",
                           received, data, expected[received]);
                if (last !== (received == count-1) || keep !== 4'hf)
                    $fatal(1, "Incorrect TLAST or TKEEP");
                rms_rad = rms_rad + ($itor(data) * 2.0 * PI / 4194304.0)**2;
                if (pattern == 5) $fdisplay(fd, "%0d", data);
                received++;
            end
            tick();
        end
        if (received != count || status !== ((count << 8) | 4) || valid)
            $fatal(1, "Expected exactly %d words, got %d status=%h", count, received, status);
        if (pattern == 5) $fclose(fd);
        // Verify coherent tone RMS, including droop from the lane sum and CIC.
        if (pattern == 4) begin
            rms_rad = $sqrt(rms_rad / count);
            x = PI * tone_hz / FABRIC_HZ;
            theory_rad = 2.0 * PI * 16.0 / $sqrt(2.0) *
                         ($sin(x) / (8.0 * $sin(x/8.0))) *
                         ($sin(32*x) / (32.0 * $sin(x)))**3;
            $display("At %0.0f Hz, RMS %0.7f rad, theory %0.7f rad", tone_hz, rms_rad, theory_rad);
            // The exact integer response is checked against the FIR above.
            // Allow 0.05 detector LSB RMS for quantization harmonics that
            // alias into the pass band even when the fundamental is removed.
            tolerance = theory_rad * 0.0001 + 0.00031;
            if (rms_rad > theory_rad + tolerance || rms_rad < theory_rad - tolerance)
                $fatal(1, "RMS disagrees beyond input quantization");
        end
        trigger = 1;
        tick();
        trigger = 0;
        repeat (120) tick();
        if (status !== ((count << 8) | 4) || valid) $fatal(1, "Retrigger without arm");
    endtask

    // Optional 190 ms transport to exercise the length MSBs and accumulator
    // rollover under DC bias. Enable with xsim -testplusarg full_shot.
    task full_shot;
        integer received;
        control = 0;
        tick();
        control = (1459200 << 8) | 1;
        lanes = {8{-20'sd314159}};
        repeat (97) tick();
        trigger = 1;
        tick();
        trigger = 0;
        received = 0;
        for (int n = 0; n < 32*1459200+128; n++) begin
            ready = n[5:0] > 2;
            if (valid && ready) begin
                if (data !== -32'sd1286795264 || last !== (received == 1459199))
                    $fatal(1, "Data or TLAST at index %d", received);
                received++;
            end
            tick();
        end
        if (received != 1459200 || status !== ((1459200 << 8) | 4))
            $fatal(1, "Incorrect 190 ms packet");
        $display("PASS: 190 ms transport, %d samples", received);
    endtask

    initial begin
        for (int i = 0; i < 94; i++) h[i] = 0;
        for (int i = 0; i < 32; i++)
            for (int j = 0; j < 32; j++)
                for (int k = 0; k < 32; k++)
                    h[i+j+k]++;
        repeat (4) tick();
        rst_n = 1;
        trigger = 1;
        tick();
        if (status != 0) $fatal(1, "Unarmed trigger");
        control = 1;
        tick();
        if (status != 32) $fatal(1, "Zero length");
        trigger = 0;
        control = 0;
        tick();
        control = (1459200 << 8) | 1;
        tick();
        if (status != 1) $fatal(1, "190 ms arm");
        control = 0;
        trigger = 1;
        tick();
        if (status != 0) $fatal(1, "Cancel before trigger");
        trigger = 0;
        run_shot(1, 3, 0);
        run_shot(64, 0, 0);
        run_shot(64, 1, 0);
        run_shot(512, 2, 0);
        run_shot(128, 4, 240000.0);
        run_shot(128, 4, 7440000.0);
        run_shot(3840, 5, 0);

        // Prolonged backpressure. Keep a stalled beat unchanged and complete
        // the original packet after recovery, marking the dropped time slots.
        control = 0;
        tick();
        control = (2 << 8) | 1;
        ready = 0;
        trigger = 1;
        lanes = {8{20'd9}};
        tick();
        trigger = 0;
        repeat (110) tick();
        lanes = {8{20'd20}};
        repeat (160) begin
            tick();
            if (!valid || last || data !== (9 << 12)) $fatal(1, "Stalled beat changed");
        end
        if (!status[3]) $fatal(1, "Overrun unreported");
        ready = 1;
        tick();
        repeat (50) tick();
        if (status !== 32'h20c) $fatal(1, "Overrun did not drain");

        // A premature disarm may not truncate the DMA nor accept another arm.
        control = 0;
        tick();
        control = (3 << 8) | 1;
        trigger = 1;
        tick();
        trigger = 0;
        control = 0;
        repeat (25) tick();
        control = (1 << 8) | 1;
        repeat (180) tick();
        if (status !== 32'h314) $fatal(1, "Interrupted record did not drain");
        run_shot(4, 2, 0);
        if ($test$plusargs("full_shot")) full_shot();
        $display("PASS: trigger, signed FIR, CIC wrap, RMS, TLAST, overflow, disarm and rearm");
        $finish;
    end
endmodule
