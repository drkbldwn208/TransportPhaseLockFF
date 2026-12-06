`timescale 1ns / 1ps
// Integrated discriminator + acquisition controls. FFT estimates are supplied
// directly so these tests do not depend on the separate vendor FFT IP model.
module laser_pll_frequency_acquisition_tb;
    reg clk=0;
    always #2 clk=~clk;
    reg rst_n=0, ready=1, phase_valid=0;
    reg signed [17:0] measured_phase=0;
    reg [4:0] average_log2=4;
    integer wave_step=0;
    always @(negedge clk) if(wave_step!=0) measured_phase<=measured_phase-wave_step;
    wire signed [31:0] fine_frequency;
    wire fine_valid, estimate_strobe, sample_fault;
    wire signed [17:0] phase_step;
    laser_pll_frequency detector(.clk(clk),.rst_n(rst_n),.measured_phase(measured_phase),
        .phase_valid(phase_valid),.average_log2(average_log2),.frequency_error(fine_frequency),
        .estimate_valid(fine_valid),.estimate_strobe(estimate_strobe),
        .phase_step(phase_step),.sample_fault(sample_fault));

    reg [31:0] acquisition_control=1, test_dc=0, control=0;
    reg [31:0] slope_gain=32'hf2800000; // 2^-15 DAC codes per frequency code.
    // Deliberately place the reference between FFT bins. Auto mode MUST use
    // fine frequency near lock, rather than treating a coarse bin as exact.
    reg [47:0] reference_frequency=(48'd400<<38)+(48'd1<<37);
    reg [9:0] fft_bin=300;
    reg fft_valid=1;
    reg [31:0] scan_range=0, scan_rate=32'h20000000, scan_control=0;
    reg [31:0] gain_control=65535;
    reg [31:0] direct_gain=32'h80000000;
    reg [31:0] direct_limits={16'd1000,16'hfc18}, direct_slew=32'd131072;
    wire signed [15:0] dac_target;
    reg signed [15:0] applied_code=0;
    reg filter_enabled=0;
    // Model the registered DAC payload, separately from its next target.
    always @(posedge clk) begin
        if(!rst_n) applied_code<=0;
        else if(ready) applied_code<=dac_target;
    end
    wire output_valid, output_saturated, direct_mode;
    wire [31:0] acquisition_status, scan_status;
    laser_pll_acquisition acquisition(.*);

    task automatic cycles(input integer n);
        repeat(n) @(negedge clk);
    endtask

    task automatic reset_all;
        @(negedge clk);
        rst_n=0; phase_valid=0; wave_step=0; measured_phase=0; ready=1;
        cycles(4);
        rst_n=1; phase_valid=1;
    endtask

    task automatic check_slew(input integer n, input integer maximum_step);
        integer previous, change;
        previous=$signed(dac_target);
        repeat(n) begin
            @(negedge clk);
            change=$signed(dac_target)-previous;
            if(change>maximum_step || change < -maximum_step)
                $fatal(1,"Discontinuous handoff/dropout: delta=%d previous=%d current=%d mode=%d",
                       change,previous,dac_target,acquisition_status[2:0]);
            previous=$signed(dac_target);
        end
    endtask

    // A handoff offset must never defeat the direct actuator voltage limits.
    // Interval20 removes only one offset code per 1,048,576 clocks, so the
    // offset is essentially constant during several complete scan cycles.
    task automatic check_slow_handoff_bounds(input integer start_code);
        integer bound_seen, minimum_seen, maximum_seen, held_code, n;
        acquisition_control=5; test_dc=start_code;
        direct_limits={16'd5000,16'hec78};
        scan_range=32'd5000<<16; scan_rate=32'h20000000; scan_control=0;
        filter_enabled=0; fft_valid=0;
        reset_all();
        cycles(4100);
        if(dac_target!=start_code || applied_code!=start_code)
            $fatal(1,"Could not establish DC baseline for bounded handoff");
        acquisition_control=7;
        check_slew(40,0);
        test_dc=0; scan_control=1; acquisition_control=4 | (20<<4);
        bound_seen=0; minimum_seen=32767; maximum_seen=-32768;
        repeat(6500) begin
            @(negedge clk);
            if(dac_target>5000 || dac_target < -5000 || applied_code>5000 || applied_code < -5000)
                $fatal(1,"Handoff offset escaped direct limits: start=%d target=%d applied=%d",
                       start_code,dac_target,applied_code);
            if(dac_target<minimum_seen) minimum_seen=$signed(dac_target);
            if(dac_target>maximum_seen) maximum_seen=$signed(dac_target);
            if((start_code>0 && dac_target==5000) || (start_code<0 && dac_target==-5000))
                bound_seen=1;
        end
        if(!bound_seen || minimum_seen>=0 || maximum_seen<=0 || acquisition_status[2:0]!=4)
            $fatal(1,"Slow handoff test did not exercise both scan signs and its limiting boundary");

        // Holding a clipped plateau must use the actual bounded command,
        // rather than any hidden pre-limit target in the handoff state.
        n=0;
        while(((start_code>0 && dac_target!=5000) || (start_code<0 && dac_target!=-5000)) && n<4096) begin
            @(negedge clk); n=n+1;
        end
        if(n==4096) $fatal(1,"Could not find scan clamp plateau for HOLD test");
        cycles(4);
        held_code=$signed(applied_code); acquisition_control=7 | (20<<4);
        check_slew(80,0);
        if(dac_target!=held_code || applied_code!=held_code || acquisition_status[2:0]!=7)
            $fatal(1,"HOLD after bounded scan restored an unclamped handoff value");
    endtask

    integer held, saw_upper, saw_lower, previous;
    initial begin
        reset_all();
        cycles(13050);
        if(acquisition_status[2:0]!=1 || dac_target!=12864 || !acquisition_status[13])
            $fatal(1,"Coarse acquisition failed: output=%d status=%h",dac_target,acquisition_status);

        // Hysteretic coarse->fine selection must have no abrupt output step.
        fft_bin=400; measured_phase=90000;
        // Ignore phase jump during this setup by re-priming before zero test.
        phase_valid=0; cycles(2); phase_valid=1;
        check_slew(13080,1);
        if(dac_target!=0 || acquisition_status[13] || acquisition_status[2:0]!=1)
            $fatal(1,"Auto mode did not settle to exact fine zero between FFT bins");

        acquisition_control=2;
        check_slew(40,1);
        if(dac_target!=0) $fatal(1,"Fine zero changed during explicit mode selection");
        // 15 MHz error => 16000 phase codes/sample => 1000 DAC codes.
        wave_step=16000;
        cycles(80);
        if(dac_target!=1000) $fatal(1,"Fine frequency slope/sign mismatch: %d",dac_target);
        phase_valid=0; wave_step=0;
        check_slew(1100,1);
        if(dac_target!=0 || !output_valid || !acquisition_status[9])
            $fatal(1,"Invalid external-error measurement did not ramp to zero");
        measured_phase=-120000; phase_valid=1;
        check_slew(80,1);
        if(dac_target!=0 || !fine_valid || acquisition_status[9])
            $fatal(1,"Recovery emitted a false phase-dependent DC error");

        // Frequency scans work as a virtual setpoint. Returning to center
        // restores zero error without changing the measured phase/NCO.
        scan_range=32'd32768000; scan_control=1;
        cycles(2600);
        if(scan_status==0 && dac_target==0) $fatal(1,"Frequency scan did not move");
        scan_control=0;
        cycles(1600);
        if(scan_status!=0 || dac_target!=0) $fatal(1,"Frequency scan did not return to zero");

        // A rejected direct-mode request must not reset a frequency scan that
        // is still driving the active error output.
        scan_control=1;
        while(dac_target!=1000) @(negedge clk);
        scan_control=3;
        cycles(40);
        held=$signed(dac_target);
        filter_enabled=1; acquisition_control=4;
        check_slew(40,0);
        if(dac_target!=held || acquisition_status[2:0]!=2)
            $fatal(1,"Blocked direct request changed active frequency-scan offset");

        // Direct voltage scan: clamp its range, then hold the ACTUAL command.
        acquisition_control=4; test_dc=200; scan_range=32'd3000<<16; scan_control=0;
        cycles(40);
        if(acquisition_status[2:0]!=2 || direct_mode || !acquisition_status[5] || !acquisition_status[9])
            $fatal(1,"Direct mode must remain pending while the output IIR is enabled");
        filter_enabled=0;
        cycles(1200);
        if(acquisition_status[2:0]!=4 || !direct_mode || dac_target!=200)
            $fatal(1,"Direct mode was not admitted after disabling the output IIR");
        scan_control=1;
        saw_upper=0; saw_lower=0;
        cycles(240);
        repeat(3000) begin
            @(negedge clk);
            if(dac_target>1000 || dac_target < -1000) $fatal(1,"Voltage scan left its clamps");
            if(dac_target==1000) saw_upper=1;
            if(dac_target==-1000) saw_lower=1;
        end
        if(!saw_upper || !saw_lower) $fatal(1,"Voltage scan did not exercise both clamps");
        // Capture a stable plateau, leaving ample time before the next tick.
        while(dac_target!=1000) @(negedge clk);
        cycles(4);
        held=$signed(dac_target); acquisition_control=7;
        check_slew(1000,0);
        if(dac_target!=held || acquisition_status[2:0]!=7) $fatal(1,"Actual-voltage hold failed");
        acquisition_control=6;
        check_slew(1200,0);
        if(dac_target!=held || acquisition_status[2:0]!=6)
            $fatal(1,"Voltage-scan offset leaked into the direct frequency servo");

        // Direct frequency integration preserves voltage and only then makes
        // bounded corrections. Invalid phase holds voltage instead of zeroing.
        wave_step=-1600;
        check_slew(1200,2);
        if(dac_target>=held || dac_target<held-20) $fatal(1,"Direct integral correction/slew failed");
        phase_valid=0; wave_step=0; cycles(20);
        held=$signed(dac_target);
        check_slew(1000,0);
        if(dac_target!=held || !acquisition_status[9]) $fatal(1,"Direct dropout did not hold actual voltage");
        phase_valid=1; measured_phase=65536;
        check_slew(1200,0);
        if(dac_target!=held || acquisition_status[9]) $fatal(1,"Direct zero-frequency recovery disturbed voltage");
        acquisition_control=7;
        check_slew(40,0);
        if(acquisition_status[2:0]!=7) $fatal(1,"Direct integral->hold did not complete");

        // Pending coarse/fine source changes must survive DAC backpressure.
        acquisition_control=1; test_dc=0; scan_range=0; scan_control=0;
        cycles(2000);
        if(dac_target!=0) $fatal(1,"Return to frequency error did not settle at zero");
        ready=0; fft_bin=300; cycles(20); held=$signed(dac_target);
        if(held!=0) $fatal(1,"DAC command changed while not ready");
        ready=1;
        check_slew(13000,1);
        if(dac_target!=12864 || !acquisition_status[13]) $fatal(1,"Deferred source handoff failed");
        // Even-Nyquist images use a negative DDS frequency. Coarse FFT bins
        // must use that same signed image before subtracting the reference.
        reference_frequency=-((48'd400<<38)+(48'd1<<37));
        cycles(40);
        if(dac_target!=-12864) $fatal(1,"Negative-alias coarse polarity is reversed");
        fft_bin=400;
        check_slew(13080,1);
        if(dac_target!=0 || acquisition_status[13])
            $fatal(1,"Negative-alias coarse/fine handoff did not recover exact zero");

        check_slow_handoff_bounds(4000);
        check_slow_handoff_bounds(-4000);

        // Literal DC intentionally permits the full signed DAC range. On
        // entering a bounded integral mode, its hard limit takes precedence
        // over preserving an already out-of-range command. Allow the existing
        // handoff/DAC register latency, then require the actual output bound.
        acquisition_control=5; test_dc=7000; scan_control=0;
        reset_all();
        cycles(7100);
        if(dac_target!=7000 || applied_code!=7000) $fatal(1,"Literal DC baseline was unexpectedly clamped");
        acquisition_control=6 | (20<<4);
        cycles(40);
        if(acquisition_status[2:0]!=6 || dac_target!=5000 || applied_code!=5000)
            $fatal(1,"Out-of-range DC->integrator did not clamp to direct upper limit: target=%d applied=%d",
                   dac_target,applied_code);
        check_slew(1000,0);
        $display("PASS: integrated fine zero, coarse/fine handoff, frequency scan/recenter, dropout/recovery, direct voltage clamps/hold/integrator, slow handoff bounds, DAC backpressure");
        $finish;
    end
endmodule
