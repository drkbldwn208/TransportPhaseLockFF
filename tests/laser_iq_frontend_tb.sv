`timescale 1ns/1ps
// Compare the modified full laser path with the saved B0 source.
// FFT is an identical deterministic stub in both: acquisition is forced fine.
module laser_pll_fft(input wire clk,rst_n,input wire [127:0] adc_data,
    input wire adc_valid,input wire [15:0] minimum_peak,
    output wire [9:0] peak_bin,output wire estimate_valid,output wire [31:0] fft_status);
    assign peak_bin=417; assign estimate_valid=rst_n; assign fft_status=0;
endmodule
module laser_iq_frontend_tb;
    reg clk=0;
    always #2.034505208 clk=~clk;
    reg rst_n=0, valid=1, ready=1;
    reg [127:0] adc_data=0;
    reg [31:0] control=32'h00400000;
    wire [223:0] out_new,out_old;
    wire adc_ready_new,adc_ready_old,dac_valid_new,dac_valid_old;
    wire [31:0] phase_new,phase_old,freq_new,freq_old;
    wire signed [23:0] monitor_i,monitor_q;
    wire monitor_valid;
    `define PORTS \
        .clk(clk),.rst_n(rst_n),.s_axis_tdata(adc_data),.s_axis_tvalid(valid), \
        .m_axis_tready(ready),.frequency_low(32'h55555555),.frequency_high(32'h0001682a), \
        .control(control),.phase_offset(32'hfa800000),.acquisition_control(32'h00200002), \
        .test_dc(0),.tracking_control(4),.scan_range(0),.scan_rate(0),.scan_control(0), \
        .gain_control(32'd65535),.direct_gain(0),.direct_limits(0),.direct_slew(0), \
        .iir_control(0),.iir_b0(0),.iir_b1(0),.iir_pole(0)
    laser_pll dut(`PORTS,.s_axis_tready(adc_ready_new),.m_axis_tdata(out_new),
        .m_axis_tvalid(dac_valid_new),.phase_status(phase_new),.frequency_status(freq_new),
        .monitor_i(monitor_i),.monitor_q(monitor_q),.monitor_valid(monitor_valid));
    laser_pll_baseline baseline(`PORTS,.s_axis_tready(adc_ready_old),.m_axis_tdata(out_old),
        .m_axis_tvalid(dac_valid_old),.phase_status(phase_old),.frequency_status(freq_old));
    integer cycle=0, sample_n=0, sample_code, checked=0, muted_valid=0;
    real phase;
    initial begin
        repeat(4) @(negedge clk);
        rst_n=1;
        repeat(6000) begin
            @(negedge clk);
            // Slow FM and AM on a real 800 MHz carrier, plus a source dropout.
            for(integer k=0;k<8;k=k+1) begin
                phase=6.283185307179586*(800e6*sample_n/1966.08e6
                     +0.12*$sin(6.283185307179586*0.7e6*sample_n/1966.08e6));
                sample_code=$rtoi((16000+3000*$sin(sample_n*0.003))*$cos(phase));
                adc_data[k*16+:16]=sample_code;
                sample_n=sample_n+1;
            end
            if(cycle==300) control[0]=1;
            if(cycle==2000) control[0]=0;
            if(cycle==2300) control[0]=1;
            valid=!(cycle>=3000 && cycle<3005);
            ready=!(cycle>=4000 && cycle<4010);
            @(posedge clk); #0.1;
            if(!adc_ready_new || !adc_ready_old) $fatal(1,"ADC backpressure");
            if((cycle>500 && cycle<2000) || cycle>2500) begin
                if(out_new!==out_old || freq_new!==freq_old || phase_new!==phase_old || dac_valid_new!==dac_valid_old)
                    $fatal(1,"Feedback differs from B0 at cycle %d: dac=%h/%h phase=%h/%h freq=%h/%h valid=%b/%b",cycle,out_new[15:0],out_old[15:0],phase_new,phase_old,freq_new,freq_old,dac_valid_new,dac_valid_old);
                checked=checked+1;
            end
            if(!control[0] && cycle>40) begin
                if(out_new!==224'd0 || !monitor_valid) $fatal(1,"Muted output or independent IQ");
                if(monitor_i==0 && monitor_q==0) $fatal(1,"Muted IQ unexpectedly zero");
                muted_valid=muted_valid+1;
            end
            cycle=cycle+1;
        end
        $display("PASS: %0d full-path B0 comparison clocks; %0d muted-output valid IQ clocks",checked,muted_valid);
        $finish;
    end
endmodule
