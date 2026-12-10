`timescale 1ns / 1ps

// 125 MHz sine drive and simultaneous two-channel Red Pitaya acquisition.
// Both analog interfaces carry raw, right-aligned, signed converter codes.
module eom_fra_core (
    (* X_INTERFACE_INFO = "xilinx.com:signal:clock:1.0 clk CLK",
       X_INTERFACE_PARAMETER = "ASSOCIATED_BUSIF m_axis, ASSOCIATED_RESET rst_n, FREQ_HZ 125000000" *)
    input wire clk,
    (* X_INTERFACE_INFO = "xilinx.com:signal:reset:1.0 rst_n RST",
       X_INTERFACE_PARAMETER = "POLARITY ACTIVE_LOW" *)
    input wire rst_n,
    input wire [31:0] fcw,
    input wire [12:0] amplitude,
    input wire arm,
    input wire [31:0] sample_count,
    input wire [31:0] adc_data,
    output wire [31:0] dac_data,
    output wire [4:0] status,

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
    // The top 12 phase bits address 4096 points per turn. Quarter-wave
    // coefficients are round(8192*sin(pi*i/2048)), i=0..1023.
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
    wire [13:0] dac_magnitude = (product + 27'd4096) >> 13;
    reg signed [13:0] dac1;
    assign dac_data = {16'b0, {2{dac1[13]}}, dac1};

    always @(posedge clk) begin
        if (!rst_n) begin
            phase <= 0;
            peak <= 0;
            negative <= 0;
            amplitude_delayed <= 0;
            product <= 0;
            product_negative <= 0;
            dac1 <= 0;
        end else begin
            phase <= phase + fcw;
            peak <= phase[30] && quadrant_phase == 0;
            negative <= phase[31];
            amplitude_delayed <= amplitude;
            product <= magnitude_q13 * amplitude_delayed;
            product_negative <= negative;
            dac1 <= product_negative ? -dac_magnitude : dac_magnitude;
        end
    end

    // CIC integration and decimation run continuously, including while idle.
    // The three differencers use consecutive 125 MHz cycles per output.
    reg [2:0] divide_by_8;
    reg [2:0] comb_valid;
    wire decimate = divide_by_8 == 3'd7;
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
    reg [31:0] remaining;
    assign m_axis_tkeep = 4'b1111;
    assign status = {near_rail2, near_rail1, overflow, busy, done};
    wire signed [15:0] adc1_raw = adc_data[15:0];
    wire signed [15:0] adc2_raw = adc_data[31:16];

    always @(posedge clk) begin
        if (!rst_n || !arm) begin
            // Disarm also flushes the local stream register during an abort.
            arm_prev <= 0;
            busy <= 0;
            done <= 0;
            overflow <= 0;
            near_rail1 <= 0;
            near_rail2 <= 0;
            remaining <= 0;
            m_axis_tvalid <= 0;
            m_axis_tlast <= 0;
            m_axis_tdata <= 0;
        end else begin
            arm_prev <= 1;
            if (!arm_prev) begin
                remaining <= sample_count;
                busy <= (sample_count != 0);
                done <= (sample_count == 0);
            end
            // Detect ADC clipping before averaging can conceal it.
            if (busy) begin
                if (adc1_raw <= -16'sd8191 || adc1_raw >= 16'sd8190)
                    near_rail1 <= 1;
                if (adc2_raw <= -16'sd8191 || adc2_raw >= 16'sd8190)
                    near_rail2 <= 1;
            end
            if (m_axis_tvalid && m_axis_tready) begin
                m_axis_tvalid <= 0;
                m_axis_tlast <= 0;
                if (m_axis_tlast) begin
                    busy <= 0;
                    done <= 1;
                end
            end
            if (busy && comb_valid[2] && remaining != 0) begin
                if (!m_axis_tvalid || m_axis_tready) begin
                    m_axis_tdata <= {in2, in1};
                    m_axis_tvalid <= 1;
                    m_axis_tlast <= remaining == 1;
                    remaining <= remaining - 1'b1;
                end else begin
                    // Preserve the stalled beat. A later sample fills the
                    // missing count so DMA still terminates. Reject this frame.
                    overflow <= 1;
                end
            end
        end
    end
endmodule

module eom_fra_cic8 (
    input wire clk,
    input wire rst_n,
    input wire signed [15:0] adc_sample,
    input wire [2:0] comb_enable,
    output wire signed [15:0] filtered
);
    // CIC3, decimation 8, differential delay 1. The DC gain of 8^3
    // requires nine growth bits. All integrators and combs wrap modulo
    // 2^25; the final difference is bounded for every signed 16-bit input.
    reg signed [24:0] integral1, integral2, integral3;
    reg signed [24:0] previous1, previous2, previous3;
    reg signed [24:0] difference1, difference2, difference3;
    assign filtered = difference3[24:9];  // DC-normalized raw ADC codes

    always @(posedge clk) begin
        if (!rst_n) begin
            integral1 <= 0;
            integral2 <= 0;
            integral3 <= 0;
            previous1 <= 0;
            previous2 <= 0;
            previous3 <= 0;
            difference1 <= 0;
            difference2 <= 0;
            difference3 <= 0;
        end else begin
            integral1 <= integral1 + adc_sample;
            integral2 <= integral2 + integral1;
            integral3 <= integral3 + integral2;
            if (comb_enable[0]) begin
                difference1 <= integral3 - previous1;
                previous1 <= integral3;
            end
            if (comb_enable[1]) begin
                difference2 <= difference1 - previous2;
                previous2 <= difference1;
            end
            if (comb_enable[2]) begin
                difference3 <= difference2 - previous3;
                previous3 <= difference2;
            end
        end
    end
endmodule
