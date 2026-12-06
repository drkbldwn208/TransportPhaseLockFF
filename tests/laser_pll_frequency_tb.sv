`timescale 1ns / 1ps
// A separate integer model checks every result and its pipeline timing.
module laser_pll_frequency_tb;
    reg clk=0;
    always #2 clk=~clk;
    reg rst_n=0, phase_valid=0;
    reg signed [17:0] measured_phase=0;
    reg [4:0] average_log2=0;
    wire signed [31:0] frequency_error;
    wire estimate_valid, estimate_strobe, sample_fault;
    wire signed [17:0] phase_step;
    laser_pll_frequency dut(.*);

    integer cycle=0, checked_results=0, model_log2=31, count=0;
    integer queue_read=0, queue_write=0, last_result=0, model_previous=0;
    integer ready_cycle[0:15], expected_result[0:15];
    reg model_previous_valid=0, model_valid=0, model_fault=0;
    reg expected_strobe;
    longint signed total=0, difference, magnitude, converted;

    always @(posedge clk) begin
        cycle=cycle+1;
        expected_strobe=0;
        if (!rst_n) begin
            model_log2=31;
            model_fault=0;
            count=0; total=0; model_previous_valid=0; model_valid=0;
            queue_read=0; queue_write=0; last_result=0;
        end else if (!phase_valid || average_log2!=model_log2 || average_log2>16) begin
            if ((!phase_valid && model_previous_valid) || average_log2>16) model_fault=1;
            model_log2=average_log2;
            count=0; total=0; model_previous_valid=0; model_valid=0;
            queue_read=0; queue_write=0; last_result=0;
        end else begin
            if (model_previous_valid) begin
                difference=model_previous-$signed(measured_phase);
                if (difference>=131072) difference=difference-262144;
                if (difference < -131072) difference=difference+262144;
                total=total+difference;
                count=count+1;
                if (count==(1 << model_log2)) begin
                    magnitude=total < 0 ? -total : total;
                    if (model_log2<=11) converted=magnitude << (11-model_log2);
                    else converted=(magnitude+(64'd1 << (model_log2-12))) >> (model_log2-11);
                    expected_result[queue_write%16]=total < 0 ? -converted : converted;
                    ready_cycle[queue_write%16]=cycle+5;
                    queue_write=queue_write+1;
                    count=0; total=0;
                end
            end
            model_previous=$signed(measured_phase);
            model_previous_valid=1;
            if (queue_read!=queue_write && ready_cycle[queue_read%16]==cycle) begin
                expected_strobe=1;
                last_result=expected_result[queue_read%16];
                queue_read=queue_read+1;
                model_valid=1;
                checked_results=checked_results+1;
            end
        end
        #0.1;
        if (estimate_strobe !== expected_strobe)
            $fatal(1,"Strobe mismatch at cycle %d, Nlog=%d",cycle,average_log2);
        if (estimate_valid !== model_valid)
            $fatal(1,"Validity mismatch at cycle %d",cycle);
        if ($signed(frequency_error) !== last_result)
            $fatal(1,"Frequency mismatch at cycle %d: actual %d expected %d",cycle,frequency_error,last_result);
        if (sample_fault !== model_fault)
            $fatal(1,"Sticky sample fault mismatch at cycle %d",cycle);
    end

    task automatic reset_detector(input integer window_log2);
        @(negedge clk); rst_n=0; phase_valid=0; average_log2=window_log2;
        repeat(3) @(negedge clk);
        rst_n=1; phase_valid=1;
    endtask

    task automatic ramp(input integer window_log2, input integer delta_numerator,
                        input integer denominator, input integer samples,
                        input integer initial_phase);
        longint signed unwrapped_numerator;
        real requested_hz, estimated_hz, tolerance_hz;
        reset_detector(window_log2);
        unwrapped_numerator=initial_phase*denominator;
        for(integer n=0;n<samples;n=n+1) begin
            @(negedge clk);
            measured_phase=unwrapped_numerator/denominator;
            unwrapped_numerator=unwrapped_numerator-delta_numerator;
        end
        // Independent physical-unit check: one phase-code endpoint error plus
        // half a reported frequency code bounds quantization of a clean ramp.
        requested_hz=937.5*delta_numerator/denominator;
        estimated_hz=$signed(frequency_error)*0.457763671875;
        tolerance_hz=937.5/(1 << window_log2)+0.2288818359375;
        if (!estimate_valid || estimated_hz-requested_hz > tolerance_hz ||
            requested_hz-estimated_hz > tolerance_hz)
            $fatal(1,"Frequency calibration: expected %f Hz, got %f Hz, tolerance %f Hz",
                   requested_hz,estimated_hz,tolerance_hz);
    endtask

    // 16 accumulated phase codes /65536 gives exactly +/-0.5 output codes.
    // Confirm that both signs round away from zero, not toward -infinity.
    task automatic half_code(input integer direction);
        reset_detector(16);
        measured_phase=0;
        repeat(4) @(negedge clk);
        for(integer n=0;n<16;n=n+1) begin
            @(negedge clk); measured_phase=measured_phase-direction;
        end
        repeat(65540) @(negedge clk);
        if (!estimate_valid || frequency_error!=direction)
            $fatal(1,"Half-code rounding must be symmetric: direction=%d result=%d",direction,frequency_error);
    endtask

    initial begin
        // Exact +/-100 MHz average increments, quantized onto 18-bit phase.
        ramp(0,320000,3,150,125000);
        ramp(0,-320000,3,150,-125000);
        ramp(10,320000,3,3200,125000);
        ramp(10,-320000,3,3200,-125000);
        ramp(16,320000,3,131100,125000);
        ramp(16,-320000,3,131100,-125000);
        ramp(16,1,1000,131100,70000);
        ramp(16,-1,1000,131100,-70000);
        // Worst signed endpoint and phase-independent zero-frequency output.
        ramp(16,-131072,1,65560,100);
        ramp(0,131071,1,30,-90000);
        ramp(0,-131072,1,30,90000);
        ramp(10,0,1,2100,127777);
        if (frequency_error!=0) $fatal(1,"Static arbitrary phase must give zero frequency error");
        // At the reference frequency, every constant phase (including both
        // sides of the atan2 branch cut) must yield EXACTLY zero, not +/-1 LSB.
        ramp(0,0,1,30,0);
        ramp(10,0,1,2100,131071);
        ramp(10,0,1,2100,-131072);
        ramp(10,0,1,2100,65536);
        ramp(10,0,1,2100,-65536);
        if (frequency_error!=0) $fatal(1,"Reference-frequency zero depends on absolute phase");
        half_code(1);
        half_code(-1);

        // Discard a partial block at a sample gap. The new arbitrary phase
        // must not become a false frequency pulse on resuming the stream.
        ramp(10,123,1,1300,10000);
        @(negedge clk); phase_valid=0;
        repeat(2) @(negedge clk);
        phase_valid=1; measured_phase=-120000;
        repeat(1040) @(negedge clk);
        if (frequency_error!=0 || !sample_fault) $fatal(1,"Gap re-prime failed");

        // Change averaging while old estimates are still in the pipeline.
        ramp(0,200,1,50,20000);
        @(negedge clk); average_log2=10; measured_phase=33333;
        repeat(1040) @(negedge clk);
        if (frequency_error!=0 || sample_fault) $fatal(1,"Configuration flush failed");
        @(negedge clk); average_log2=17;
        repeat(10) @(negedge clk);
        if (estimate_valid || !sample_fault) $fatal(1,"Unsupported averaging must be invalid");
        @(negedge clk); average_log2=31;
        repeat(10) @(negedge clk);
        @(negedge clk); average_log2=0;
        repeat(20) @(negedge clk);
        if (!estimate_valid || frequency_error!=0) $fatal(1,"Recovery after invalid configuration failed");
        $display("PASS: %0d frequency estimates; +/-100 MHz wraps, N=1/1024/65536, signed limits/rounding, static phase, gaps and configuration flushing",checked_results);
        $finish;
    end
endmodule
