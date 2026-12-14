`timescale 1ns/1ps
// Exercise one sweep through all three profiles without resetting the PL.
module tb;
    reg clk = 0, rst_n = 0, arm = 0;
    reg [31:0] adc = 0;
    reg [3:0] mode = 0;
    reg [12:0] probe = 0;
    wire [31:0] dac, stream;
    wire [15:0] eq;
    wire [4:0] flags;
    wire valid, last;
    wire [3:0] keep;

    eom_falc_controller dut (
        .clk(clk), .rst_n(rst_n), .mode(mode), .adc_data(adc),
        .fcw(32'h40000000), .amplitude(probe), .dac_data(dac), .eq_status(eq),
        .arm(arm), .sample_count(32'd64), .status(flags),
        .m_axis_tdata(stream), .m_axis_tvalid(valid), .m_axis_tkeep(keep),
        .m_axis_tlast(last), .m_axis_tready(1'b1)
    );
    always #4 clk = ~clk;

    integer files, fin, fout, i, count, got, total, warm;
    reg [31:0] sample;
    reg [1:0] bank_id = 0;
    reg saw_pos = 0, saw_neg = 0;
    initial begin
        fin = $fopen("input.bin", "rb");
        fout = $fopen("output.bin", "wb");
        files = $fopen("length.txt", "r");
        if (!fin || !fout || !files) $fatal(1,"Missing test vectors");
        got = $fscanf(files, "%d", total);
        if (got != 1) $fatal(1,"Missing length");
        repeat (20) @(negedge clk);
        if (dac !== 0 || eq !== 16'hD5E0) $fatal(1,"Bad boot state");
        rst_n = 1;
        for (bank_id=0; bank_id<3; bank_id=bank_id+1) begin
            mode = {bank_id,2'b0};
            adc = 0;
            @(negedge clk);
            warm = 0;
            while (eq[5]) begin
                if (dac[15:0] !== 0 || eq[2:1] !== 0) $fatal(1,"Output during settling");
                warm = warm+1;
                if (warm > 65536) $fatal(1,"Stuck busy");
                @(negedge clk);
            end
            if (warm < 65535 || eq[4:3] !== bank_id) $fatal(1,"Wrong profile or settling time");
            // Begin vectors at the four-sample averaging boundary.
            if (dut.equalizer.sample_phase !== 4'b0001) $fatal(1,"Bad alignment");
            for (i=0;i<total;i=i+1) begin
                if ($fread(sample,fin)!=4) $fatal(1,"Missing sample");
                mode = {bank_id,sample[17:16]};
                adc = {~sample[15:0],sample[15:0]};
                probe = i >= 100 && i < 500 ? 13'd1234 : 0;
                @(negedge clk);
                if (eq[15:1] !== {10'h357,1'b0,bank_id,sample[17:16]}) $fatal(1,"Bad readback eq=%h mode=%h sample=%h profile=%h",eq,mode,sample,bank_id);
                if (^dac === 1'bx || dac[15:14] !== {2{dac[13]}}) $fatal(1,"Bad DAC coding");
                if (i>110 && i<500) begin
                    if ($signed(dac[31:16]) == 1234) saw_pos = 1;
                    if ($signed(dac[31:16]) == -1234) saw_neg = 1;
                end
                if (i>510 && dac[31:16] !== 0) $fatal(1,"OUT2 failed to mute");
                $fwrite(fout,"%c%c",dac[7:0],{1'b0,eq[0],dac[13:8]});
            end
            // Switching to a different active profile without first requesting
            // mute must leave the selected bank unchanged and inhibit OUT1.
            mode = (bank_id==2) ? 4'd2 : 4'd10;
            adc = {16'd1234, -16'sd456};
            repeat (40) @(negedge clk);
            if (dac[15:0] !== 0 || eq[4:1] !== {bank_id,2'b0}) $fatal(1,"Hot switch");
            mode = 4'hc;
            repeat (10) @(negedge clk);
            if (eq[4:1] !== {bank_id,2'b0}) $fatal(1,"Reserved bank");
            mode = {bank_id,2'b11};
            repeat (10) @(negedge clk);
            if (dac[15:0] !== 0 || eq[2:1] !== 0) $fatal(1,"Reserved mode");
            // Both physical ADC lanes must retain their sign and order.
            arm = 1;
            count = 0;
            repeat (600) begin
                @(negedge clk);
                if (valid) begin
                    count = count+1;
                    if (stream !== {16'd1234,-16'sd456} || keep!==15 || last!==(count==64))
                        $fatal(1,"Recorder data or framing");
                end
            end
            if (count!=64 || flags!==1) $fatal(1,"Bad DMA length/status");
            arm = 0;
            @(negedge clk);
            $display("PASS profile %0d",bank_id);
        end
        if (!saw_pos || !saw_neg) $fatal(1,"No independent OUT2 tone");
        $fclose(fin);
        $fclose(fout);
        $finish;
    end
endmodule
