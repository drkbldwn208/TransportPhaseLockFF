`timescale 1ns / 1ps

// Input word is (mode << 16) | two's-complement 14-bit ADC code.
// Binary input file is big endian for $fread. The output is little endian.
module tb;
    reg clk = 0;
    reg rst_n = 0;
    reg [1:0] mode = 0;
    reg [31:0] adc_data = 0;
    wire [31:0] dac_data;
    wire clipped;
    integer fin, fout;
    reg [31:0] sample;

    eom_equalizer dut(.clk(clk), .rst_n(rst_n), .adc_data(adc_data),
                      .mode(mode), .dac_data(dac_data), .clipped(clipped));
    always #4 clk = !clk;

    initial begin
        fin = $fopen("input.bin", "rb");
        fout = $fopen("output.bin","wb");
        if (!fin || !fout) $fatal(1, "Cannot open waveform files");
        repeat (16) @(negedge clk);
        rst_n = 1;
        while ($fread(sample, fin) == 4) begin
            mode = sample[17:16];
            adc_data = {18'b0, sample[13:0]};
            @(negedge clk);
            $fwrite(fout, "%c%c", dac_data[7:0], {1'b0,clipped,dac_data[13:8]});
            if (^dac_data === 1'bx || dac_data[31:16] !== 0)
                $fatal(1,"Invalid DAC output");
        end
        $fclose(fin);
        $fclose(fout);
        $finish;
    end
endmodule
