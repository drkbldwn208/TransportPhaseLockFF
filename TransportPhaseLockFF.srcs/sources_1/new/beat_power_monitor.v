`timescale 1ns / 1ps

// Passive beat power in ADC counts squared. No ready signal or control writes.
// Lane zero contains the simultaneous signed I and Q samples for this monitor.
module beat_power_monitor (
    (* X_INTERFACE_PARAMETER = "ASSOCIATED_BUSIF I:Q, ASSOCIATED_RESET rst_n" *)
    input  wire         clk,
    input  wire         rst_n,
    (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 I TDATA" *)
    input  wire [127:0] I_tdata,
    (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 I TVALID" *)
    input  wire         I_tvalid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 Q TDATA" *)
    input  wire [127:0] Q_tdata,
    (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 Q TVALID" *)
    input  wire         Q_tvalid,
    output reg   [31:0] power
);
    // 245.76 MHz / 3751 = 65.52 kHz. Stride 3751 samples different
    // phases of the 170 MHz carrier. 2^16 samples give tau = 1.00026 s.
    wire pair_valid = I_tvalid && Q_tvalid;
    reg [11:0] divider;
    wire take_sample = (divider == 12'd0);
    reg [3:0] step;
    reg signed [15:0] sample, saved_q;
    reg signed [31:0] square;
    reg [47:0] accumulator;

    always @(posedge clk) begin
        if (!rst_n) begin
            divider <= 12'd0;
            step <= 4'b0;
        end else begin
            divider <= take_sample ? 12'd3750 : divider - 1'b1;
            step <= {step[2:0], take_sample};
        end
    end

    // Serialize a matched pair through one signed multiplier. Missing data
    // contributes zero, so a stopped stream cannot hold a stale high reading.
    always @(posedge clk) begin
        if (take_sample) begin
            sample <= pair_valid ? I_tdata[15:0] : 16'd0;
            saved_q <= pair_valid ? Q_tdata[15:0] : 16'd0;
        end else if (step[0]) begin
            sample <= saved_q;
        end
        if (step[0] || step[1])
            square <= sample * sample;
    end

    // A <- A - floor(A/65536) + I^2 + Q^2. The low 16 bits retain
    // fractional power. Even two -32768 samples fit (2^47 at equilibrium).
    always @(posedge clk) begin
        if (!rst_n) begin
            accumulator <= 48'd0;
            power <= 32'd0;
        end else begin
            if (step[0])
                accumulator <= accumulator - {16'd0, power};
            else if (step[1] || step[2])
                accumulator <= accumulator + {16'd0, square};
            if (step[3])
                power <= accumulator[47:16];
        end
    end
endmodule
