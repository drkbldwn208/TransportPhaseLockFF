`timescale 1ns/1ps
// Exercise the exported RTL, including real AXI-Lite writes and AXIS handshakes.
// counts_average emits one-clock pulses, regardless of TREADY. The mux is always ready.
module tb_stream;
    reg clk = 0, rst_n = 0, shot_active = 0;
    always #2.035 clk = !clk;
    reg [31:0] config_word = 0;
    reg [15:0] request = 2000, pd_dac = 1000, counts = 0;
    reg counts_valid = 0;
    wire counts_ready, output_valid;
    wire signed [15:0] output_code;

    reg [5:0] awaddr = 0;
    reg [31:0] wdata = 0;
    reg awvalid = 0, wvalid = 0;
    wire awready, wready, bvalid;
    wire [1:0] bresp;

    photon_counter_controller dut(
        .ap_clk(clk), .ap_rst_n(rst_n), .shot_active(shot_active),
        .shot_config(config_word), .nominal_request(request), .pd_dac(pd_dac),
        .counts_in_TDATA(counts), .counts_in_TVALID(counts_valid), .counts_in_TREADY(counts_ready),
        .dac_out_TDATA(output_code), .dac_out_TVALID(output_valid), .dac_out_TREADY(1'b1),
        .s_axi_ctrl_AWADDR(awaddr), .s_axi_ctrl_AWVALID(awvalid), .s_axi_ctrl_AWREADY(awready),
        .s_axi_ctrl_WDATA(wdata), .s_axi_ctrl_WSTRB(4'hf),
        .s_axi_ctrl_WVALID(wvalid), .s_axi_ctrl_WREADY(wready),
        .s_axi_ctrl_BVALID(bvalid), .s_axi_ctrl_BREADY(1'b1), .s_axi_ctrl_BRESP(bresp),
        .s_axi_ctrl_ARVALID(1'b0), .s_axi_ctrl_ARADDR(6'd0), .s_axi_ctrl_RREADY(1'b1)
    );

    task write_reg(input [5:0] addr, input [31:0] value);
        begin
            @(negedge clk); awaddr = addr; awvalid = 1;
            do @(posedge clk); while (!awready);
            @(negedge clk); awvalid = 0; wdata = value; wvalid = 1;
            do @(posedge clk); while (!wready);
            @(negedge clk); wvalid = 0;
            do @(posedge clk); while (!bvalid);
            if (bresp !== 0) $fatal(1, "AXI write failed");
        end
    endtask

    reg check_output = 0;
    integer sent = 0, received = 0, cycle = 0, i;
    integer expected[0:1023], sent_cycle[0:1023];
    integer min_delay = 999, max_delay = 0;
    always @(posedge clk) begin
        cycle = cycle + 1;
        if (counts_valid && counts_ready !== 1)
            $fatal(1, "Dropped bin at %0t", $time);
        if (check_output && output_valid) begin
            if (received >= sent || output_code !== expected[received])
                $fatal(1, "Mode %d bin %d got %d expected %d", config_word[1:0],
                       received, output_code, expected[received]);
            if (cycle - sent_cycle[received] > max_delay) max_delay = cycle - sent_cycle[received];
            if (cycle - sent_cycle[received] < min_delay) min_delay = cycle - sent_cycle[received];
            received = received + 1;
        end
    end

    // Call these tasks on a falling clock edge.
    task begin_shot(input integer word);
        begin
            @(negedge clk); config_word = word;
            repeat (20) @(negedge clk);
            shot_active = 1;
            repeat (20) @(negedge clk);
            check_output = 1;
        end
    endtask

    task send_bin(input integer n, input integer result, input integer ticks);
        begin
            counts = n; counts_valid = 1;
            expected[sent] = result;
            sent_cycle[sent] = cycle + 1;
            sent = sent + 1;
            @(negedge clk); counts_valid = 0; counts = 0;
            repeat (ticks-1) @(negedge clk);
        end
    endtask

    task end_shot;
        begin
            repeat (32) @(negedge clk);
            if (sent != received) $fatal(1, "Missing outputs: %d / %d", received, sent);
            check_output = 0;
            shot_active = 0;
            repeat (20) @(negedge clk);
            if (output_valid !== 1 || output_code !== 0) $fatal(1, "No reset command");
        end
    endtask

    initial begin
        repeat (20) @(negedge clk); rst_n = 1;
        write_reg('h18, 2);          // 2 counts/bin
        write_reg('h20, -8 << 18);   // signed Q10.18
        write_reg('h28, -2 << 18);
        write_reg('h30, 41);
        write_reg('h10, 1);

        begin_shot(1);               // Legacy direct DAC mode
        send_bin(0, 20, 1230);
        send_bin(0, 24, 1230);
        send_bin(0, 28, 1230);
        end_shot();

        begin_shot((12 << 3) | 2);   // Edge engagement, limit +/-12 request codes
        send_bin(65535, 0, 1230);    // straddling bin
        send_bin(0, 0, 1230);        // first full bin initializes P
        send_bin(0, 4, 1230);
        send_bin(0, 8, 1230);
        send_bin(0, 12, 1230);
        for (i=0; i<256; i=i+1) send_bin(0, 12, 1);
        send_bin(3, -12, 1230);      // reverse immediately after saturation
        pd_dac = 32767;
        send_bin(0, -12, 1230);      // can't increase power at top rail
        pd_dac = 1000;
        send_bin(0, -8, 1230);
        end_shot();

        begin_shot((24 << 16) | (100 << 3) | 7);
        send_bin(65535, 0, 1);
        for (i=0; i<16; i=i+1) send_bin(i<8 ? 1 : 2, 0, 1); // 24 == threshold
        for (i=0; i<16; i=i+1) send_bin(i<7 ? 1 : 2, 0, 1); // 25 qualifies
        send_bin(2, 0, 1);
        send_bin(0, 20, 1);
        send_bin(65535, -21, 1);     // full count range and negative slew
        send_bin(0, 20, 1);
        end_shot();

        begin_shot((3 << 16) | (100 << 3) | 3);
        send_bin(9, 0, 1230);
        send_bin(3, 0, 1230);
        send_bin(4, 0, 1230);
        send_bin(2, 0, 1230);
        send_bin(4, -20, 1230);
        end_shot();

        $display("PASS %d AXIS bins, output delay %d to %d clocks", received, min_delay, max_delay);
        $finish;
    end
    initial #1000000 $fatal(1,"Timeout");
endmodule
