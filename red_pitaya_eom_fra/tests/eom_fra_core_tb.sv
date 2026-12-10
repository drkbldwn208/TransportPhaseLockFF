`timescale 1ns / 1ps

module eom_fra_core_tb;
    reg clk = 0;
    always #4 clk = !clk;
    reg rst_n = 0;
    reg [31:0] fcw = 0, sample_count = 0, adc_data = 0;
    reg [12:0] amplitude = 0;
    reg arm = 0, ready = 1;
    wire [31:0] dac_data, data;
    wire [4:0] status;
    wire [3:0] keep;
    wire valid, last;
    eom_fra_core dut (.clk(clk), .rst_n(rst_n), .fcw(fcw), .amplitude(amplitude),
        .arm(arm), .sample_count(sample_count), .adc_data(adc_data),
        .dac_data(dac_data), .status(status), .m_axis_tdata(data), .m_axis_tkeep(keep),
        .m_axis_tvalid(valid), .m_axis_tlast(last), .m_axis_tready(ready));

    reg [31:0] noise = 32'h5f21a47d;
    integer pattern = 0;
    // Each raw pair has one sample time. Fields have independent signs
    // and include full-scale DC, broadband input, and isolated near rails.
    always @(negedge clk) begin
        noise = {noise[30:0], noise[31] ^ noise[21] ^ noise[1] ^ noise[0]};
        case (pattern)
            0: adc_data = {16'sd2917, -16'sd2695};
            1: adc_data = {{3{noise[12]}}, noise[12:0], {3{noise[25]}}, noise[25:13]};
            2: adc_data = {16'sd1, 16'sd8190};
            3: adc_data = {-16'sd8191, -16'sd391};
            4: adc_data = {16'sh8000, 16'sh7fff};
        endcase
    end

    integer fir_weight[0:21];
    integer i, j, k;
    initial begin
        for (i=0; i<22; i=i+1) fir_weight[i] = 0;
        for (i=0; i<8; i=i+1)
            for (j=0; j<8; j=j+1)
                for (k=0; k<8; k=k+1)
                    fir_weight[i+j+k] = fir_weight[i+j+k]+1;
    end

    integer hist1[0:31], hist2[0:31], tick = 0;
    integer tap, acc1, acc2, index, accepted = 0, expected_len = 0;
    reg [31:0] expected_pair, stalled_pair;
    reg stalled = 0, stalled_last;
    always @(posedge clk) begin
        if (!rst_n) begin
            tick = 0;
            for (tap=0; tap<32; tap=tap+1) begin
                hist1[tap] = 0;
                hist2[tap] = 0;
            end
        end else begin
            if (arm && stalled && (!valid || data !== stalled_pair || last !== stalled_last))
                $fatal(1, "Stream changed during backpressure at tick %0d", tick);
            stalled = arm && valid && !ready;
            stalled_pair = data;
            stalled_last = last;
            if (arm && valid && ready) begin
                if (data !== expected_pair || keep !== 4'hf)
                    $fatal(1, "ADC pair %0d, got %h expected %h at tick %0d",
                           accepted, data, expected_pair, tick);
                accepted = accepted + 1;
                if (last !== (accepted == expected_len) || !status[1] || status[0])
                    $fatal(1, "TLAST/busy/done mismatch at pair %0d", accepted);
            end
            hist1[tick & 31] = $signed(adc_data[15:0]);
            hist2[tick & 31] = $signed(adc_data[31:16]);
            if (arm && status[1] && (tick % 8 == 2) && tick >= 10 &&
                (!valid || ready) && !(valid && last)) begin
                // Direct convolution of three 8-tap boxcars. Six clocks
                // separate the newest input from loading the AXI output.
                acc1 = 0;
                acc2 = 0;
                for (tap=0; tap<22; tap=tap+1) begin
                    index = (tick-6-tap) & 31;
                    acc1 = acc1 + fir_weight[tap]*hist1[index];
                    acc2 = acc2 + fir_weight[tap]*hist2[index];
                end
                expected_pair[15:0] = acc1 >>> 9;
                expected_pair[31:16] = acc2 >>> 9;
            end
            tick = tick + 1;
        end
    end

    reg check_dds = 1;
    reg [31:0] expected_phase = 0;
    integer drive_now = 0, drive1 = 0, drive2 = 0, drive3 = 0, q13_abs;
    real sine;
    always @(posedge clk) begin
        if (!rst_n) begin
            expected_phase = 0;
            drive1 = 0;
            drive2 = 0;
            drive3 = 0;
        end else if (check_dds) begin
            sine = $sin(6.2831853071795864769 * expected_phase[31:20] / 4096.0);
            q13_abs = $rtoi(8192.0*(sine < 0 ? -sine : sine) + 0.5);
            drive_now = (q13_abs*amplitude + 4096) >> 13;
            drive3 = drive2;
            drive2 = drive1;
            drive1 = sine < 0 ? -drive_now : drive_now;
            expected_phase = expected_phase + fcw;
            #1;
            if ($signed(dac_data[15:0]) !== drive3 || dac_data[31:16] !== 0)
                $fatal(1, "DAC produced %h, expected OUT1 %0d", dac_data, drive3);
        end
    end

    task start_frame(input integer length);
        begin
            @(negedge clk);
            accepted = 0;
            expected_len = length;
            sample_count = length;
            arm = 1;
            @(negedge clk);
            if (length != 0 && status !== 5'b00010)
                $fatal(1, "ARM failed: status %b", status);
        end
    endtask
    task disarm;
        begin
            @(negedge clk);
            arm = 0;
            @(negedge clk);
            if (status !== 0 || valid) $fatal(1, "Disarm failed");
        end
    endtask
    task finish_frame(input [4:0] expected_status);
        begin
            wait (status[0]);
            @(negedge clk);
            if (accepted != expected_len || status !== expected_status || valid)
                $fatal(1, "Expected %0d pairs, status %b; got %0d pairs, status %b",
                       expected_len, expected_status, accepted, status);
            repeat (10) @(negedge clk);
            if (status !== expected_status || valid) $fatal(1, "DONE did not latch");
            disarm;
        end
    endtask

    initial begin
        repeat (4) @(negedge clk);
        rst_n = 1;
        fcw = 32'h00100000;   // visit all 4096 addresses in one turn
        amplitude = 8191;
        repeat (4110) @(negedge clk);
        fcw = 32'h03a3b435;
        amplitude = 1111;
        repeat (200) @(negedge clk);
        amplitude = 0;
        repeat (5) @(negedge clk);
        if (dac_data !== 0) $fatal(1, "Mute failed");
        check_dds = 0;

        start_frame(0);
        finish_frame(5'b00001);
        start_frame(1);
        ready = 0;
        wait(valid);
        repeat (30) @(negedge clk);   // hold TLAST; no later sample is required
        if (status !== 5'b00010 || !last) $fatal(1, "Premature completion or overflow");
        ready = 1;
        finish_frame(5'b00001);

        start_frame(8);
        wait(valid);
        @(negedge clk);
        ready = 0;
        repeat (3) @(negedge clk);   // elastic register covers a short stall
        ready = 1;
        finish_frame(5'b00001);

        pattern = 1;
        start_frame(70021);          // exercise lengths beyond 64 Ki pairs
        sample_count = 2;            // hardware must retain the armed length
        finish_frame(5'b00001);

        start_frame(12);
        ready = 0;
        wait(valid);
        repeat (40) @(negedge clk);
        if (status !== 5'b00110) $fatal(1, "Missing dropped-sample flag");
        ready = 1;
        finish_frame(5'b00101);

        start_frame(25);
        pattern = 2;
        repeat (4) @(negedge clk);
        if (status[4:3] !== 2'b01) $fatal(1, "Missing IN1 raw rail");
        pattern = 3;
        repeat (4) @(negedge clk);
        if (status[4:3] !== 2'b11) $fatal(1, "Missing IN2 raw rail");
        pattern = 1;
        finish_frame(5'b11001);

        pattern = 4;                 // check full signed 16-bit CIC growth
        start_frame(40);
        finish_frame(5'b11001);
        pattern = 0;
        start_frame(100);
        ready = 0;
        wait(valid);
        disarm;                      // synchronous abort flushes pending output
        ready = 1;
        start_frame(5);
        finish_frame(5'b00001);
        $display("PASS: DDS/OUT2/mute, CIC3 pair timing and sign, 70021-pair capture, AXI stalls, TLAST, rail flags, abort/rearm");
        $finish;
    end
    initial begin
        #6000000;
        $fatal(1, "Timeout waiting for capture completion");
    end
endmodule
