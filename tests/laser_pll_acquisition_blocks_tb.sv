`timescale 1ns / 1ps
module laser_pll_acquisition_blocks_tb;
    reg clk=0;
    always #2 clk=~clk;
    reg rst_n=0;

    reg signed [31:0] frequency_word=0;
    reg scale_valid=0, invert=0;
    reg [31:0] gain_word=32'h00800000;
    wire signed [15:0] scaled_code;
    wire scaled_valid, scaled_sat;
    laser_pll_frequency_scale scale(.clk(clk),.rst_n(rst_n),.frequency_word(frequency_word),
        .valid(scale_valid),.gain_word(gain_word),.invert(invert),
        .dac_code(scaled_code),.output_valid(scaled_valid),.saturated(scaled_sat));

    reg [31:0] scan_control=0, scan_range=1000, scan_rate=32'h20000000;
    reg voltage_mode=0;
    wire scan_tick, moving, scan_fault;
    wire signed [31:0] scan_offset;
    laser_pll_scan scan(.clk(clk),.rst_n(rst_n),.control(scan_control),
        .range_word(scan_range),.rate_word(scan_rate),.voltage_mode(voltage_mode),
        .tick(scan_tick),.offset_word(scan_offset),.moving(moving),.fault(scan_fault));

    reg direct_tick=0, arm=0, error_valid=0;
    reg signed [15:0] error_code=0, initial_code=0;
    reg [31:0] integral_gain=32'h80000000, slew=32'd131072;
    reg [31:0] limits={16'd100,16'hff9c};
    wire signed [15:0] direct_code;
    wire direct_sat, configured;
    laser_pll_direct_frequency direct_loop(.clk(clk),.rst_n(rst_n),.tick(direct_tick),.arm(arm),
        .error_code(error_code),.initial_code(initial_code),.error_valid(error_valid),
        .gain_word(integral_gain),.slew_word(slew),.limits_word(limits),
        .output_code(direct_code),.saturated(direct_sat),.configured(configured));

    reg signed [15:0] fade_input=32767;
    reg fade_valid=1, fade_sat=0;
    reg [31:0] fade_control=32'h0000ffff;
    wire signed [15:0] faded_code;
    wire faded_valid, faded_sat, ramping;
    laser_pll_output_gain fade(.clk(clk),.rst_n(rst_n),.input_code(fade_input),
        .input_valid(fade_valid),.input_saturated(fade_sat),.control(fade_control),
        .output_code(faded_code),.output_valid(faded_valid),.output_saturated(faded_sat),.ramping(ramping));

    // Check the scaler with unrelated signed integer arithmetic. Includes
    // cycle-by-cycle input changes, gain exponent bounds and pipeline validity.
    integer expected_code[0:3], scale_checks=0, exponent;
    reg expected_valid[0:3], expected_sat[0:3];
    longint signed value, magnitude, quantized;
    integer shift;
    always @(posedge clk) begin
        if (!rst_n) begin
            for(integer k=0;k<4;k=k+1) begin
                expected_code[k]=0; expected_valid[k]=0; expected_sat[k]=0;
            end
        end else begin
            for(integer k=3;k>0;k=k-1) begin
                expected_code[k]=expected_code[k-1];
                expected_valid[k]=expected_valid[k-1]; expected_sat[k]=expected_sat[k-1];
            end
            exponent=$signed(gain_word[31:24]);
            expected_valid[0]=scale_valid && exponent>=-16 && exponent<=16;
            expected_code[0]=0; expected_sat[0]=0;
            if(expected_valid[0]) begin
                value=longint'($signed(frequency_word))*longint'({1'b0,gain_word[23:0]});
                if(invert) value=-value;
                magnitude=value<0 ? -value : value;
                shift=24-exponent;
                quantized=(magnitude+(64'd1 << (shift-1))) >> shift;
                if(value<0) quantized=-quantized;
                expected_sat[0]=quantized>32767 || quantized < -32768;
                expected_code[0]=quantized>32767 ? 32767 : quantized < -32768 ? -32768 : quantized;
            end
        end
        #0.1;
        if (scaled_valid!==expected_valid[3] || scaled_sat!==expected_sat[3] ||
            $signed(scaled_code)!==expected_code[3])
            $fatal(1,"Scale pipeline mismatch: got %d/%d/%d expected %d/%d/%d",
                   scaled_code,scaled_valid,scaled_sat,expected_code[3],expected_valid[3],expected_sat[3]);
        if(scaled_valid) scale_checks=scale_checks+1;
    end

    task automatic next_scan_tick;
        @(negedge clk);
        while(!scan_tick) @(negedge clk);
        @(posedge clk);
        repeat(2) @(negedge clk);
    endtask

    task automatic integral_update(input integer error_value, input integer expected);
        @(negedge clk); error_code=error_value; error_valid=1; direct_tick=1;
        @(negedge clk); direct_tick=0;
        repeat(6) @(negedge clk);
        if ($signed(direct_code)!=expected) $fatal(1,"Integral output %d expected %d",direct_code,expected);
    endtask

    integer test_value, previous_fade, expected_triangle[0:8];
    initial begin
        repeat(4) @(negedge clk); rst_n=1;
        for(integer e=-17;e<=17;e=e+1) begin
            for(integer p=0;p<2;p=p+1) begin
                for(integer n=0;n<12;n=n+1) begin
                    @(negedge clk);
                    case(n)
                        0:test_value=0; 1:test_value=1; 2:test_value=-1;
                        3:test_value=5; 4:test_value=-5;
                        5:test_value=65535; 6:test_value=-65535;
                        7:test_value=1000000; 8:test_value=-1000000;
                        9:test_value=32'h7fffffff; 10:test_value=32'h80000000;
                        default:test_value=17;
                    endcase
                    frequency_word=test_value; invert=p;
                    gain_word={e[7:0],24'h800000}; scale_valid=n!=11;
                end
            end
        end
        @(negedge clk); scale_valid=0;
        repeat(8) @(negedge clk);

        // Exact unity, including the signed DAC endpoint; monotonic gain ramp.
        if(faded_code!=32767 || ramping || !faded_valid) $fatal(1,"Unity fade gain failed");
        fade_input=-32768;
        repeat(3) @(negedge clk);
        if(faded_code!=-32768) $fatal(1,"Negative unity fade gain failed");
        fade_input=32767; fade_control=32'h0002fff7;
        repeat(3) @(negedge clk);
        previous_fade=faded_code;
        repeat(50) begin
            @(negedge clk);
            if(faded_code>previous_fade) $fatal(1,"Gain reduction is not monotonic");
            previous_fade=faded_code;
        end
        if(ramping || faded_code!=32763) $fatal(1,"Fade endpoint %d",faded_code);
        fade_input=17; repeat(3) @(negedge clk);
        if(faded_code!=17) $fatal(1,"Positive fractional-gain rounding failed");
        fade_input=-17; repeat(3) @(negedge clk);
        if(faded_code!=-17) $fatal(1,"Negative fractional-gain rounding failed");
        fade_input=0; repeat(3) @(negedge clk);
        if(faded_code!=0) $fatal(1,"Zero input changed under fractional gain");
        fade_input=32767;
        fade_control=0;
        repeat(65550) @(negedge clk);
        if(ramping || faded_code!=0) $fatal(1,"Zero output gain failed");
        fade_valid=0;
        repeat(3) @(negedge clk);
        if(faded_valid) $fatal(1,"Fade validity did not propagate");

        // Scanner starts at center, traverses both endpoints without wrapping.
        expected_triangle[0]=0; expected_triangle[1]=500; expected_triangle[2]=1000;
        expected_triangle[3]=500; expected_triangle[4]=0; expected_triangle[5]=-500;
        expected_triangle[6]=-1000; expected_triangle[7]=-500; expected_triangle[8]=0;
        scan_control=1;
        for(integer n=0;n<9;n=n+1) begin
            next_scan_tick();
            if(scan_offset!=expected_triangle[n]) $fatal(1,"Scan triangle %d: got %d",n,scan_offset);
        end
        scan_control=3;
        next_scan_tick();
        test_value=scan_offset;
        repeat(3) next_scan_tick();
        if(scan_offset!=test_value || moving) $fatal(1,"Scan pause failed");
        scan_control=0;
        repeat(3) next_scan_tick();
        if(scan_offset!=0 || moving) $fatal(1,"Frequency scan did not recenter");
        voltage_mode=1; scan_control=1;
        next_scan_tick(); next_scan_tick();
        scan_control=0;
        next_scan_tick(); test_value=scan_offset;
        repeat(3) next_scan_tick();
        if(scan_offset!=test_value || test_value==0 || moving) $fatal(1,"Voltage scan did not hold");
        scan_range=32'h80000001;
        repeat(3) next_scan_tick();
        if(!scan_fault || moving || scan_offset!=test_value) $fatal(1,"Invalid scan range changed held output");
        scan_range=1000;
        scan_control=4;
        repeat(3) next_scan_tick();
        if(scan_offset!=0) $fatal(1,"Explicit voltage center failed");
        scan_rate=0;
        #0.1;
        if(!scan_fault || moving) $fatal(1,"Invalid scan rate not flagged");

        // A direct-voltage integrator starts at the actual held command, limits
        // both signs of slew and stops integrating during signal loss.
        initial_code=10; arm=1;
        repeat(3) @(negedge clk);
        if(direct_code!=10 || !configured) $fatal(1,"Direct integral initialization failed");
        integral_update(20,12);
        integral_update(-20,10);
        error_valid=0;
        repeat(5) begin
            @(negedge clk); direct_tick=1;
            @(negedge clk); direct_tick=0;
            repeat(6) @(negedge clk);
        end
        if(direct_code!=10) $fatal(1,"Invalid measurement integrated stale error");
        arm=0; repeat(2) @(negedge clk);
        initial_code=99; arm=1; repeat(3) @(negedge clk);
        integral_update(20,100);
        if(!direct_sat) $fatal(1,"Integral upper saturation not reported");
        integral_update(-20,98);
        if(direct_sat) $fatal(1,"Integrator did not recover from rail");
        arm=0; repeat(2) @(negedge clk);
        initial_code=-99; arm=1; repeat(3) @(negedge clk);
        integral_update(-20,-100);
        if(!direct_sat) $fatal(1,"Integral lower saturation not reported");
        integral_update(20,-98);
        arm=0; repeat(2) @(negedge clk);
        initial_code=0; integral_gain=32'h40000000; arm=1;
        repeat(3) @(negedge clk);
        integral_update(1,0); integral_update(1,0); integral_update(1,0); integral_update(1,1);
        arm=0; repeat(2) @(negedge clk); arm=1;
        repeat(3) @(negedge clk);
        integral_update(-1,-1); integral_update(-1,-1); integral_update(-1,-1); integral_update(-1,-1);
        // Arming with invalid limits must not prevent initialization when the
        // software finishes setting valid limits. No stale integrator state.
        limits={16'd5,16'd5}; initial_code=55;
        repeat(4) @(negedge clk);
        limits={16'd100,16'hff9c};
        repeat(4) @(negedge clk);
        if(direct_code!=55) $fatal(1,"Late valid configuration did not initialize direct controller");
        integral_update(0,55);
        $display("PASS: %0d frequency-scale results; triangle/freeze/recenter, exact-unity/zero fade, direct integral slew/rails/dropout/fractional state",scale_checks);
        $finish;
    end
endmodule
