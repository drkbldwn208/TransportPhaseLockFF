`timescale 1ns / 1ps

// Simultaneously record physical IN1 (optical IF) and IN2 (electrical
// pickoff). IN1 -> OUT1 uses the loop FRA equalizer continuously; OUT2
// delivers the same phase-reset burst on every shot.
// pre_samples, burst_samples and total_samples count 64 ns sample periods.
module eom_ringdown (
    (* X_INTERFACE_INFO = "xilinx.com:signal:clock:1.0 clk CLK",
       X_INTERFACE_PARAMETER = "ASSOCIATED_BUSIF m_axis, ASSOCIATED_RESET rst_n, FREQ_HZ 125000000" *)
    input wire clk,
    (* X_INTERFACE_INFO = "xilinx.com:signal:reset:1.0 rst_n RST",
       X_INTERFACE_PARAMETER = "POLARITY ACTIVE_LOW" *)
    input wire rst_n,
    input wire [1:0] mode,
    input wire arm,
    input wire [31:0] fcw,
    input wire [12:0] amplitude,
    input wire [31:0] pre_samples,
    input wire [31:0] burst_samples,
    input wire [31:0] total_samples,
    input wire [31:0] adc_data,
    output wire [31:0] dac_data,
    output wire [3:0] eq_status,
    output wire [31:0] status,

    (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 m_axis TDATA" *)
    output reg [31:0] m_axis_tdata,
    (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 m_axis TKEEP" *)
    output wire [3:0] m_axis_tkeep,
    (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 m_axis TVALID" *)
    output reg m_axis_tvalid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 m_axis TLAST" *)
    output reg m_axis_tlast,
    (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 m_axis TREADY" *)
    input wire m_axis_tready
);
    // Continuously running matched CICs preserve the baseline before arming.
    reg [2:0] divide_by_8;
    reg [2:0] comb_valid;
    wire decimate = divide_by_8 == 3'd7;
    wire sample_ready = comb_valid[2];
    always @(posedge clk) begin
        if (!rst_n) begin
            divide_by_8 <= 0;
            comb_valid <= 0;
        end else begin
            divide_by_8 <= divide_by_8 + 1'b1;
            comb_valid <= {comb_valid[1:0], decimate};
        end
    end
    wire [15:0] in1, in2;
    wire [2:0] comb_enable = {comb_valid[1:0], decimate};
    eom_fra_cic8 adc1_filter (clk, rst_n, adc_data[15:0], comb_enable, in1);
    eom_fra_cic8 adc2_filter (clk, rst_n, adc_data[31:16], comb_enable, in2);

    reg arm_prev, busy, done, overflow, near_rail1, near_rail2;
    reg burst_gate;
    reg [31:0] pre_left, burst_left, physical_left, dma_left;
    reg [31:0] shot_fcw;
    reg [12:0] shot_amplitude;
    assign m_axis_tkeep = 4'b1111;
    assign status = {24'h524402, 3'd0, near_rail2, near_rail1, overflow, busy, done};
    wire signed [15:0] adc1_raw = adc_data[15:0];
    wire signed [15:0] adc2_raw = adc_data[31:16];

    always @(posedge clk) begin
        if (!rst_n || !arm) begin
            arm_prev <= 0;
            busy <= 0;
            done <= 0;
            overflow <= 0;
            near_rail1 <= 0;
            near_rail2 <= 0;
            burst_gate <= 0;
            pre_left <= 0;
            burst_left <= 0;
            physical_left <= 0;
            dma_left <= 0;
            m_axis_tdata <= 0;
            m_axis_tvalid <= 0;
            m_axis_tlast <= 0;
            shot_fcw <= 0;
            shot_amplitude <= 0;
        end else begin
            arm_prev <= 1;
            if (!arm_prev) begin
                pre_left <= pre_samples;
                burst_left <= burst_samples;
                physical_left <= total_samples;
                dma_left <= total_samples;
                shot_fcw <= fcw;
                shot_amplitude <= amplitude;
                busy <= total_samples != 0;
                done <= total_samples == 0;
            end
            if (busy) begin
                if (adc1_raw <= -16'sd8191 || adc1_raw >= 16'sd8190)
                    near_rail1 <= 1;
                if (adc2_raw <= -16'sd8191 || adc2_raw >= 16'sd8190)
                    near_rail2 <= 1;
            end

            // The drive follows elapsed sample clocks even if the capture FIFO
            // fills. Keep the timeline independent of DDR backpressure.
            if (sample_ready) begin
                burst_gate <= 0;
                if (busy && physical_left != 0) begin
                    physical_left <= physical_left - 1'b1;
                    if (pre_left != 0)
                        pre_left <= pre_left - 1'b1;
                    else if (burst_left != 0) begin
                        burst_gate <= 1;
                        burst_left <= burst_left - 1'b1;
                    end
                end
            end

            if (m_axis_tvalid && m_axis_tready) begin
                m_axis_tvalid <= 0;
                m_axis_tlast <= 0;
                if (m_axis_tlast) begin
                    busy <= 0;
                    done <= 1;
                end
            end
            if (busy && sample_ready && dma_left != 0) begin
                if (!m_axis_tvalid || m_axis_tready) begin
                    m_axis_tdata <= {in2, in1};
                    m_axis_tvalid <= 1;
                    m_axis_tlast <= dma_left == 1;
                    dma_left <= dma_left - 1'b1;
                end else begin
                    // Preserve the live AXIS word and eventually finish the
                    // packet. Software rejects this shot if any sample was lost.
                    overflow <= 1;
                end
            end
        end
    end

    reg [31:0] phase;
    wire [9:0] quadrant_phase = phase[29:20];
    wire [9:0] rom_addr = phase[30] ? -quadrant_phase : quadrant_phase;
    reg [13:0] sine_rom [0:1023];
    initial $readmemh("eom_sine_q13.mem", sine_rom);
    reg [13:0] rom_value;
    always @(posedge clk)
        rom_value <= sine_rom[rom_addr];

    reg peak, negative, product_negative;
    reg [12:0] amplitude_delayed;
    reg [26:0] product;
    wire [13:0] magnitude_q13 = peak ? 14'd8192 : rom_value;
    wire [13:0] magnitude = (product + 27'd4096) >> 13;
    reg signed [13:0] dac2;
    wire [31:0] equalizer_output;
    wire clipped;
    eom_equalizer equalizer (
        .clk(clk), .rst_n(rst_n), .mode(mode), .adc_data(adc_data),
        .dac_data(equalizer_output), .clipped(clipped)
    );
    assign eq_status = {1'b1, mode, clipped};
    assign dac_data = {{2{dac2[13]}}, dac2, equalizer_output[15:0]};

    always @(posedge clk) begin
        if (!rst_n || !arm) begin
            phase <= 0;
            peak <= 0;
            negative <= 0;
            amplitude_delayed <= 0;
            product <= 0;
            product_negative <= 0;
            dac2 <= 0;
        end else begin
            phase <= burst_gate ? phase + shot_fcw : 32'd0;
            amplitude_delayed <= burst_gate ? shot_amplitude : 13'd0;
            peak <= phase[30] && quadrant_phase == 0;
            negative <= phase[31];
            product <= magnitude_q13 * amplitude_delayed;
            product_negative <= negative;
            dac2 <= product_negative ? -magnitude : magnitude;
        end
    end
endmodule
