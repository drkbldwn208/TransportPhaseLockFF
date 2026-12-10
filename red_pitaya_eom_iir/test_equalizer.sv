`timescale 1ns / 1ps

// check_rtl.py writes one mode and one signed ADC code per fabric clock.
// Sample at the falling edge, after all rising-edge register updates settle.
module tb;
    reg clk = 0;
    reg rst_n = 0;
    reg [1:0] mode = 0;
    reg [31:0] adc_data = 0;
    wire [31:0] dac_data;
    wire clipped;

    integer stimulus_file, output_file;
    integer mode_word, adc_code;

    eom_equalizer dut (
        .clk(clk),
        .rst_n(rst_n),
        .adc_data(adc_data),
        .mode(mode),
        .dac_data(dac_data),
        .clipped(clipped)
    );

    always #4 clk = !clk;

    initial begin
        stimulus_file = $fopen("stimulus.txt", "r");
        output_file = $fopen("output.txt", "w");
        if (!stimulus_file || !output_file) $fatal(1, "Cannot open simulation files");
        repeat (16) @(negedge clk);
        rst_n = 1;
        while ($fscanf(stimulus_file, "%d %d", mode_word, adc_code) == 2) begin
            adc_data = adc_code;
            mode = mode_word;
            @(negedge clk);
            $fdisplay(output_file, "%d %d", $signed(dac_data[13:0]), clipped);
            if (dac_data[31:16] !== 0) $fatal(1, "OUT2 must remain zero");
        end
        $fclose(stimulus_file);
        $fclose(output_file);
        $finish;
    end
endmodule
