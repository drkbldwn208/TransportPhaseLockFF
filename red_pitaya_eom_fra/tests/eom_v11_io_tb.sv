`timescale 1ns / 1ps

// Original STEMlab 125-14 v1.1 schematic sheets 4/5 and AD9767 Rev G
// Fig. 64. Connector OUT1 is DAC port 2 (IQSEL low); OUT2 is port 1.
module eom_v11_io_tb;
    reg clk125 = 0, clk250 = 0, clk250_minus45 = 0;
    always #4 clk125 = !clk125;
    initial begin #4; clk250 = 1; forever #2 clk250 = !clk250; end
    initial begin #3.5; clk250_minus45 = 1; forever #2 clk250_minus45 = !clk250_minus45; end

    reg rst_n = 0, locked = 0, tx_valid = 1;
    reg [31:0] drive = 0;
    reg [13:0] bus_ada = 0, bus_adb = 0;
    wire [31:0] received;
    wire adc_csn, adc_valid, iqclk, iqwrt, iqsel, iqreset, tx_ready;
    wire [13:0] dda;
    ltc2145_adc_v1_1 adc(.aclk(clk125), .adc_dat_a(bus_ada), .adc_dat_b(bus_adb),
        .adc_csn(adc_csn), .m_axis_tvalid(adc_valid), .m_axis_tdata(received));
    generator_dac dac(.aclk(clk125), .ddr_clk(clk250), .wrt_clk(clk250_minus45),
        .locked(locked), .aresetn(rst_n), .s_axis_tdata(drive), .s_axis_tvalid(tx_valid),
        .s_axis_tready(tx_ready), .dac_clk(iqclk), .dac_wrt(iqwrt), .dac_sel(iqsel),
        .dac_rst(iqreset), .dac_dat(dda));

    reg check_data = 0;
    reg [13:0] registered_a = 8191, registered_b = 8191, expected_out1, expected_out2;
    always @(posedge clk125) begin
        // The FPGA output register feeds SAME_EDGE DDR, which transfers both
        // slots of the preceding signed sample pair on this 125 MHz cycle.
        expected_out1 = registered_a;
        expected_out2 = registered_b;
        if (!rst_n || !locked) begin
            registered_a = 8191;
            registered_b = 8191;
        end else if (tx_valid) begin
            registered_a = 8191 - $signed(drive[15:0]);
            registered_b = 8191 - $signed(drive[31:16]);
        end
    end

    realtime last_iqclk = 0, last_bus_transition = 0;
    always @(posedge iqclk) last_iqclk = $realtime;
    always @(dda or iqsel) last_bus_transition = $realtime;
    integer port1_writes = 0, port2_writes = 0;
    always @(posedge iqwrt) begin
        if (check_data) begin
            if (iqsel !== clk125) $fatal(1,"Wrong select on DAC write");
            // UNISIM clocks have equal nominal propagation delays. These are
            // checks of relative RTL phases, not post-route/PCB skew margins.
            if ($realtime-last_iqclk < 0.499 || $realtime-last_iqclk > 0.501)
                $fatal(1,"IQCLK must rise 0.5 ns before IQWRT");
            if ($realtime-last_bus_transition < 1.99 || $realtime-last_bus_transition > 2.01)
                $fatal(1,"Data/SEL launch must precede the write by 2 ns");
            if (iqsel) begin
                if (dda !== expected_out2) $fatal(1,"DAC port1 / CN4 OUT2 code mismatch");
                port1_writes = port1_writes+1;
            end else begin
                if (dda !== expected_out1) $fatal(1,"DAC port2 / CN3 OUT1 code mismatch");
                port2_writes = port2_writes+1;
            end
        end
    end

    integer i;
    reg signed [15:0] in1_counts, in2_counts;
    initial begin
        // The Vivado glbl model asserts global reset for its initial 100 ns.
        repeat (24) @(negedge clk125);
        if (iqreset !== 1 || dda !== 14'd8191) $fatal(1,"Reset output must be midpoint");
        locked = 1;
        rst_n = 1;
        repeat (5) @(negedge clk125);
        if (iqreset !== 0 || !adc_csn || !adc_valid || !tx_ready) $fatal(1,"Enable/reset mismatch");
        check_data = 1;
        for (i=0; i<16384; i=i+1) begin
            in1_counts = i - 8192;
            in2_counts = ((i*73 + 517) & 16383) - 8192;
            bus_ada = 8191 - in1_counts;
            bus_adb = 8191 - in2_counts;
            drive = {in2_counts, in1_counts};
            @(posedge clk125); #0.2;
            if (received !== {in2_counts, in1_counts}) $fatal(1,"Signed IN1/IN2 packing mismatch");
            @(negedge clk125);
        end
        drive = 32'h0000ffff;  // OUT1 = -1, OUT2 = 0
        repeat (4) @(negedge clk125);
        tx_valid = 0;
        drive = 32'h0123abcd;
        repeat (4) @(negedge clk125);
        rst_n = 0;
        repeat (4) @(negedge clk125);
        if (iqreset !== 1 || registered_a != 8191 || registered_b != 8191) $fatal(1,"Mute on reset failed");
        if (port1_writes < 16384 || port2_writes < 16384) $fatal(1,"Missing DAC slots");
        $display("PASS: v1.1 ADC paired signed codes and DAC CN3/CN4 order, midpoint, reset, hold, IQCLK/IQWRT relative phase");
        $finish;
    end
endmodule
