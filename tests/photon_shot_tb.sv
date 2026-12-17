`timescale 1ns/1ps
// Drive both asynchronous inputs, the real DMA6 streamer and the packaged
// photon HLS. The PD output is held at a known code to test DAC ownership.
module photon_shot_tb;
    bit clk, gpio_clk, rst_n, l17, g13, manual, manual_setpoint;
    always #2.035 clk = !clk;
    always #5.000 gpio_clk = !gpio_clk;
    wire shot, engage, start, active, photon_active;
    bit [31:0] control, duration;
    wire [31:0] config_word;
    bit [15:0] pd=1000, n;
    wire [15:0] dac, request, baseline, raw, trim;
    bit nvalid;
    wire nready, tvalid, tready;
    wire ready;
    bit [31:0] payload;
    bit valid,last;
    integer starts=0, engages=0;
    bit photon_pin, use_counter;
    wire photon_edge, bin_valid;
    wire [15:0] bin_count;
    pmod_sync_edge detector(.clk(clk),.rst_n(rst_n),.pmod_in(photon_pin),.sync_edge(photon_edge));
    counts_average counter(.clk(clk),.rst_n(rst_n),.gpio_clk(gpio_clk),.gpio_ncycles(16'd1230),
        .input_edge(photon_edge),.m_axis_tdata(bin_count),.m_axis_tvalid(bin_valid),.m_axis_tready(nready));

    pmod_debounce_sync a(.clk(clk),.rst_n(rst_n),.async_pin(l17),.clear_latch(1'b0),.event_pulse(shot));
    pmod_debounce_sync b(.clk(clk),.rst_n(rst_n),.async_pin(g13),.clear_latch(1'b0),.event_pulse(engage));
    dwell_fcw_streamer_32 dma(.ap_clk(clk),.ap_rst_n(rst_n),.start_r(start),.active_r(active),
        .s_axis_cmd_TDATA(payload),.s_axis_cmd_TVALID(valid),.s_axis_cmd_TREADY(ready),
        .s_axis_cmd_TKEEP(4'hf),.s_axis_cmd_TSTRB(4'hf),.s_axis_cmd_TLAST(last),.fcw_out(raw));
    setpoint_switch select_request(.clk(clk),.rst_n(rst_n),.sw_toggle(manual_setpoint),
        .gpio_setpoint(16'd2000),.serial_setpoint(raw),.setpoint_out(baseline));
    servo_mux mux(.clk(clk),.rst_n(rst_n),.gpio_clk(gpio_clk),.gpio_sel(control),
        .gpio_dur(duration),.trigger(shot),.engage_trigger(engage),.stream_active(active),
        .manual_setpoint(manual_setpoint),.manual_enable(manual),.manual_command(16'd0),
        .nominal_request(baseline),.dac_command_1(pd),.s_axis_tdata(trim),
        .s_axis_tvalid(tvalid),.s_axis_tready(tready),.dac_command_muxed(dac),
        .photon_active(photon_active),.shot_config(config_word),.stream_start(start),.pd_request(request));

    bit [5:0] addr;
    bit [31:0] value;
    bit awvalid,wvalid;
    wire awready,wready,bvalid;
    wire [1:0] bresp;
    photon_counter_controller ph(.ap_clk(clk),.ap_rst_n(rst_n),.shot_active(photon_active),
        .counts_in_TDATA(use_counter ? bin_count : n),
        .counts_in_TVALID(use_counter ? bin_valid : nvalid),.counts_in_TREADY(nready),
        .dac_out_TDATA(trim),.dac_out_TVALID(tvalid),.dac_out_TREADY(tready),
        .shot_config(config_word),.nominal_request(baseline),.pd_dac(pd),
        .s_axi_ctrl_AWVALID(awvalid),.s_axi_ctrl_AWREADY(awready),.s_axi_ctrl_AWADDR(addr),
        .s_axi_ctrl_WVALID(wvalid),.s_axi_ctrl_WREADY(wready),.s_axi_ctrl_WDATA(value),
        .s_axi_ctrl_WSTRB(4'hf),.s_axi_ctrl_BVALID(bvalid),.s_axi_ctrl_BREADY(1'b1),
        .s_axi_ctrl_BRESP(bresp),.s_axi_ctrl_ARADDR(6'd0),.s_axi_ctrl_ARVALID(1'b0),
        .s_axi_ctrl_RREADY(1'b1));
    always @(posedge clk) if (rst_n) begin
        if(start) starts++;
        if(engage) engages++;
        if((use_counter ? bin_valid : nvalid) && nready!==1) $fatal(1,"Dropped photon bin");
    end
    task automatic write_ctrl(input [5:0] a,input [31:0] x);
        @(negedge clk);addr=a; value=x; awvalid=1;
        do @(posedge clk); while(!awready);
        @(negedge clk);awvalid=0; wvalid=1;
        do @(posedge clk); while(!wready);
        @(negedge clk);wvalid=0;
        do @(posedge clk); while(!bvalid);
        if(bresp!==0) $fatal(1,"AXI error");
    endtask
    task automatic setup(input [31:0] word,input integer cycles);
        wait(!active && !mux.busy);
        @(negedge gpio_clk);control=word;duration=cycles;
        repeat(35) @(negedge gpio_clk);
    endtask
    task automatic pulse(input bit is_engage);
        #1.33;
        if(is_engage)g13=1;else l17=1;
        #84.2; g13=0;l17=0;
        repeat(15) @(negedge clk);
    endtask
    task automatic send(input [15:0] r,input [15:0] dwell,input bit final_word);
        @(negedge clk);payload={r,dwell};valid=1;last=final_word;
        do @(posedge clk);while(!ready);
        @(negedge clk);valid=0;last=0;
    endtask
    task automatic bin(input [15:0] counts,input integer desired);
        @(negedge clk);n=counts;nvalid=1;
        @(negedge clk);nvalid=0;
        repeat(35) @(negedge clk);
        if(config_word[1]) begin
            if(request!==desired || dac!==pd)
                $fatal(1,"mode %d count %d request %d expected %d dac %d",config_word[1:0],counts,request,desired,dac);
        end else if(dac!==desired) $fatal(1,"standalone %d expected %d",dac,desired);
    endtask
    task automatic begin_ramp(input integer cycles);
        fork pulse(0); send(2000,cycles,1); join
    endtask
    task automatic detector_bin(input integer photons, input integer expected_request);
        // Asynchronous 9 ns pulses in a 5.005 us measurement bin.
        repeat (photons) begin
            #52.37; photon_pin=1; #9; photon_pin=0;
        end
        @(posedge bin_valid); @(negedge clk);
        if (bin_count!==photons) $fatal(1,"Counter mismatch");
        repeat (20) @(negedge clk);
        if (request!==expected_request) $fatal(1,"After %0d photons expected %0d got %0d",
                                            photons, expected_request, request);
    endtask
    task automatic end_ramp;
        wait(!active);repeat(25) @(negedge clk);
        if(request!==0 || photon_active || mux.held_value!==0) $fatal(1,"shutdown");
    endtask
    initial begin
        repeat(20) @(negedge clk); rst_n=1;
        write_ctrl('h18,2); write_ctrl('h20,-8*262144); write_ctrl('h28,-2*262144);
        write_ctrl('h30,41); write_ctrl('h10,1);
        setup(1,350);pulse(0);bin(0,20);bin(0,24);
        wait(!photon_active);repeat(5) @(negedge clk);
        if(starts!=0 || dac!==0) $fatal(1,"standalone fired DMA6 or did not shut off");
        setup(2|(12<<3),1400);
        pulse(1); if(starts!=0 || photon_active) $fatal(1,"pretrigger");
        begin_ramp(1050);
        bin(0,2000); pulse(0);
        if(photon_active || starts!=1) $fatal(1,"wrong trigger");
        g13=1; #9.1;g13=0; repeat(16) @(negedge clk);
        if(photon_active) $fatal(1,"glitch");
        pulse(1);
        if(!photon_active || starts!=1 || engages!=2) $fatal(1,"engagement");
        // Frozen shot config, discard straddling and initial bin, retain 12-code cap.
        control=0; bin(15,2000);bin(0,2000);
        bin(0,2004);bin(0,2008);bin(0,2012);bin(0,2012);bin(3,1988);
        end_ramp();
        setup(3|(100<<3)|(3<<16),800);
        begin_ramp(670);
        bin(255,2000);bin(3,2000);bin(2,2000);bin(4,2000);bin(2,2000);
        bin(4,1980);bin(0,2016);
        end_ramp();
        setup(7|(20<<3)|(24<<16),1900);
        begin_ramp(1700);bin(99,2000);
        for(int i=0;i<16;i++)bin(i<8?1:2,2000);
        for(int i=0;i<16;i++)bin(i<7?1:2,2000);
        bin(2,2000); bin(0,2020); end_ramp();
        setup(2|(50<<3),310);
        begin_ramp(550);pulse(1);
        bin(4,2000);bin(0,2000);bin(0,2004);
        wait(!mux.in_window);repeat(3) @(negedge clk);
        if(!active || request!==0 || photon_active) $fatal(1,"timeout gate");
        end_ramp();
        // Zero cap retains changing feedforward including an explicit zero.
        setup(2,1400);
        fork
            pulse(0);
            begin send(1800,450,0);send(2300,320,0);send(0,100,1); end
            begin wait(active);repeat(50) @(negedge clk);pulse(1);
                bin(20,1800);bin(0,1800);bin(0,1800);
                wait(baseline==2300);bin(5,2300);
                wait(baseline==0);repeat(4) @(negedge clk);
                if(request!==0 || photon_active) $fatal(1,"zero baseline");
            end
        join
        end_ramp();
        setup(3|(100<<3)|(10<<16),600);
        begin_ramp(450);bin(3,2000);bin(9,2000);bin(9,2000);end_ramp();
        if(starts!=6) $fatal(1,"start count %d",starts);
        setup(3|(50<<3)|(3<<16),12000);
        use_counter=1;
        @(posedge bin_valid); repeat(30) @(negedge clk);
        begin_ramp(10000);
        detector_bin(6,2000); // partial
        detector_bin(3,2000); // equality is below engagement
        detector_bin(0,2000);
        detector_bin(4,2000); // qualification
        detector_bin(2,2000); // first error
        detector_bin(0,2020);
        detector_bin(3,1994);
        end_ramp();
        $display("PASS asynchronous photon pulses through the 1230-clock servo counter and nested HLS");
        $display("PASS photon HLS and streamer, L17/G13 triggers, standalone, edge and threshold, grouped bins, trigger rejection, changing ramp, cap, timeout and reset");
        $finish;
    end
    initial #500000 $fatal(1,"timeout");
endmodule
