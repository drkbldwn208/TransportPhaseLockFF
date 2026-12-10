`timescale 1ns / 1ps

// Check physical connector order, identical standalone feedback samples,
// and simultaneous capture of both analog inputs with the probe running.
module test_loop_fra;
    reg clk = 0;
    always #4 clk = !clk;
    reg rst_n = 0, arm = 0;
    reg [1:0] mode = 0;
    reg [12:0] amplitude = 0;
    reg signed [15:0] in1 = 0, in2 = 0;
    wire [31:0] adc_data = {in2, in1};
    wire [31:0] dac, data;
    wire signed [15:0] out1 = dac[15:0], out2 = dac[31:16];
    wire [4:0] status;
    wire [3:0] eq_status, keep;
    wire valid, last;

    eom_loop_fra dut (
        .clk(clk), .rst_n(rst_n), .mode(mode), .fcw(32'h02000000),
        .amplitude(amplitude), .sample_count(32'd64), .arm(arm),
        .adc_data(adc_data), .dac_data(dac), .eq_status(eq_status), .status(status),
        .m_axis_tdata(data), .m_axis_tkeep(keep), .m_axis_tvalid(valid),
        .m_axis_tlast(last), .m_axis_tready(1'b1)
    );

    // Both standalone designs produce their signal on the low DAC lane.
    wire [31:0] standalone_eq, standalone_probe;
    wire standalone_clipped;
    eom_equalizer reference_eq (
        .clk(clk), .rst_n(rst_n), .mode(mode), .adc_data(adc_data),
        .dac_data(standalone_eq), .clipped(standalone_clipped)
    );
    eom_fra_core reference_dds (
        .clk(clk), .rst_n(rst_n), .fcw(32'h02000000), .amplitude(amplitude),
        .arm(1'b0), .sample_count(32'd0), .adc_data(32'd0),
        .dac_data(standalone_probe), .m_axis_tready(1'b1)
    );

    integer j, received = 0, probe_peak = 0;
    reg [15:0] history [0:10];
    reg [1:0] previous_mode = 0;
    always @(posedge clk) begin
        for (j=10; j>0; j=j-1) history[j] = history[j-1];
        history[0] = in1;
        if (rst_n && valid) begin
            received = received+1;
            if (keep !== 4'hf || last !== (received==64))
                $fatal(1,"DMA framing error at sample %0d", received);
            // Both physical ADCs are held at distinct signed levels per frame.
            if (data !== adc_data)
                $fatal(1,"Wrong ADC lanes: captured %h, expected %h", data, adc_data);
        end
        #1;
        if (eq_status !== {1'b1, mode, standalone_clipped})
            $fatal(1,"Wrong routing revision, mode echo, or clipping status");
        if (out1 !== standalone_eq[15:0] || out2 !== standalone_probe[15:0])
            $fatal(1,"Feedback or probe DAC differs from the standalone sample");
        if (rst_n && previous_mode==1 && mode==1 && out1 !== history[10])
            $fatal(1,"OUT1 bypass delay or polarity changed");
        if (out2 > probe_peak) probe_peak = out2;
        previous_mode = mode;
    end

    task frame(input signed [15:0] response_counts, reference_counts,
               input [4:0] expected_flags);
        begin
            @(negedge clk);
            in1 = response_counts;
            in2 = reference_counts;
            repeat(48) @(negedge clk);  // settle both decimators
            received = 0;
            probe_peak = 0;
            arm = 1;
            wait(status[0]);
            @(negedge clk);
            if (status !== expected_flags || received != 64 || probe_peak != 1000)
                $fatal(1,"Unexpected flags, sample count or probe peak: %b, %0d, %0d",
                       status, received, probe_peak);
            arm = 0;
            @(negedge clk);
        end
    endtask

    integer tick;
    initial begin
        repeat(25) @(negedge clk);
        if (out1 !== 0 || out2 !== 0) $fatal(1,"Reset did not mute both outputs");
        rst_n=1;
        mode=1;
        amplitude=1000;
        for (tick=0; tick<512; tick=tick+1) begin
            @(negedge clk);
            in1=((tick*107) % 4000)-2000;
            in2=-in1;
        end
        frame(-16'sd1777, 16'sd2911, 5'b00001);
        frame(-16'sd8192, 16'sd1234, 5'b01001);
        mode=2;
        frame(-16'sd1122,  16'sd8190, 5'b10001);
        mode=0;
        frame(16'sd8191, -16'sd8192, 5'b11001);
        if (out1 !== 0) $fatal(1,"Equalizer mute leaked probe onto OUT1");
        mode=2;
        amplitude=0;
        repeat(300) @(negedge clk);
        if (out2 !== 0 || out1 === 0 || (^out1) === 1'bx)
            $fatal(1,"Expected filtered output while probe is muted");
        $display("PASS: standalone EQ/OUT1 and DDS/OUT2 bit equivalence, 10-clock bypass, physical ADC lanes, both rail flags, DMA framing and rev guard");
        $finish;
    end
    initial begin
        #40000;
        $fatal(1,"Recorder timeout");
    end
endmodule
