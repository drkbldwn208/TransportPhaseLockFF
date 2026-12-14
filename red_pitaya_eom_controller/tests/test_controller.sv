`timescale 1ns / 1ps
// Replay raw ADC1 codes and independently exercise the physical OUT2 probe.
module tb;
    reg clk = 0, rst_n = 0;
    reg [31:0] adc_data = 0;
    reg [1:0] mode = 0;
    reg [12:0] probe_amplitude = 0;
    wire [31:0] dac;
    wire [15:0] eq_status;

    eom_falc_controller dut (
        .clk(clk), .rst_n(rst_n), .mode(mode),
        .fcw(32'h40000000), .amplitude(probe_amplitude), .arm(1'b0), .sample_count(32'd0),
        .adc_data(adc_data), .dac_data(dac), .eq_status(eq_status),
        .m_axis_tready(1'b1)
    );
    always #4 clk = ~clk;
    integer fin, fout, n = 0;
    reg [31:0] sample;
    reg saw_positive = 0, saw_negative = 0;
    initial begin
        fin = $fopen("input.bin", "rb");
        fout = $fopen("output.bin", "wb");
        if (!fin || !fout) $fatal(1, "Cannot open test vectors");
        repeat (24) @(negedge clk);
        if (dac !== 32'h0 || eq_status !== 16'hC218) $fatal(1, "Unexpected reset state");
        rst_n = 1;
        while ($fread(sample, fin) == 4) begin
            mode = sample[17:16];
            // Independent changing ADC2 codes must never leak into the feedback path.
            adc_data = {~sample[15:0], sample[15:0]};
            probe_amplitude = n >= 100 && n < 500 ? 13'd1234 : 13'd0;
            @(negedge clk);
            if (n > 110 && n < 500) begin
                if ($signed(dac[31:16]) == 1234) saw_positive = 1;
                if ($signed(dac[31:16]) == -1234) saw_negative = 1;
            end
            if (n > 505 && dac[31:16] !== 0) $fatal(1,"Probe failed to mute");
            if (eq_status[15:1] !== {12'hC21, 1'b1, mode}) $fatal(1,"Bad signature/mode");
            if (^dac === 1'bx || dac[15:14] !== {2{dac[13]}}) $fatal(1,"Invalid DAC output");
            $fwrite(fout,"%c%c",dac[7:0],{1'b0,eq_status[0],dac[13:8]});
            n = n + 1;
        end
        if (!saw_positive || !saw_negative) $fatal(1,"Lost DAC2 tone");
        $fclose(fin); $fclose(fout);
        $finish;
    end
endmodule
