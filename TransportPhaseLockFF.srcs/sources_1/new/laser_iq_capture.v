`timescale 1ns / 1ps
// Independent recorder for either laser's post-DDC I/Q (8 fractional ADC bits).
// control: [0] arm, [5:1] average_log2 (0..16), [6] channel, [31:8] samples.
// status: [0] collecting, [1] last beat sent, [2] sample loss, [3] invalid input,
//         [7:4] format version = 1, [31:8] samples queued.
// Memory order on little-endian ARM: signed int32 Q, signed int32 I.
// No ready signal goes back to either laser; recorder stalls cannot stop a loop.
module laser_iq_capture (
    (* X_INTERFACE_PARAMETER = "ASSOCIATED_BUSIF m_axis, ASSOCIATED_RESET rst_n" *)
    input wire clk,
    (* X_INTERFACE_PARAMETER = "POLARITY ACTIVE_LOW" *) input wire rst_n,
    input wire signed [23:0] i0, q0, i1, q1,
    input wire valid0, valid1,
    input wire [31:0] control,
    output wire [31:0] status,
    (* X_INTERFACE_PARAMETER = "POLARITY ACTIVE_LOW" *) output wire fifo_rst_n,
    output reg [63:0] m_axis_tdata,
    output wire [7:0] m_axis_tkeep,
    output reg m_axis_tvalid,
    input wire m_axis_tready,
    output reg m_axis_tlast
);
    wire armed = control[0];
    reg started, collecting, done, lost, invalid;
    reg channel;
    reg [4:0] average_log2;
    reg [23:0] sample_limit, samples_queued;
    reg [15:0] window_count;
    reg signed [39:0] sum_i, sum_q;
    wire signed [23:0] sample_i = channel ? i1 : i0;
    wire signed [23:0] sample_q = channel ? q1 : q0;
    wire sample_valid = channel ? valid1 : valid0;
    wire [15:0] window_mask = (17'd1 << average_log2) - 1'b1;
    // Signed 24-bit input summed at most 65536 times fits exactly in 40 bits.
    wire signed [39:0] next_i = sum_i + (sample_valid ? sample_i : 24'sd0);
    wire signed [39:0] next_q = sum_q + (sample_valid ? sample_q : 24'sd0);
    wire signed [39:0] mean_i = next_i >>> average_log2;
    wire signed [39:0] mean_q = next_q >>> average_log2;

    assign fifo_rst_n = rst_n && armed;
    assign m_axis_tkeep = 8'hff;
    assign status = {samples_queued, 4'h1, invalid, lost, done, collecting};
    always @(posedge clk) begin
        if (!rst_n || !armed) begin
            started <= 0; collecting <= 0; done <= 0; lost <= 0; invalid <= 0;
            channel <= 0; average_log2 <= 0; sample_limit <= 0; samples_queued <= 0;
            window_count <= 0; sum_i <= 0; sum_q <= 0;
            m_axis_tdata <= 0; m_axis_tvalid <= 0; m_axis_tlast <= 0;
        end else begin
            if (!started) begin
                started <= 1;
                collecting <= control[31:8] != 0;
                channel <= control[6];
                average_log2 <= control[5:1] > 16 ? 5'd16 : control[5:1];
                sample_limit <= control[31:8];
            end
            if (m_axis_tvalid && m_axis_tready) begin
                m_axis_tvalid <= 0;
                if (m_axis_tlast) done <= 1;
            end
            if (collecting) begin
                // Invalid data occupies its original time slot; never hide a gap.
                if (!sample_valid) invalid <= 1;
                if (window_count == window_mask) begin
                    window_count <= 0; sum_i <= 0; sum_q <= 0;
                    if (!m_axis_tvalid || m_axis_tready) begin
                        m_axis_tdata <= {mean_i[31:0], mean_q[31:0]};
                        m_axis_tvalid <= 1;
                        m_axis_tlast <= samples_queued == sample_limit - 1'b1;
                        samples_queued <= samples_queued + 1'b1;
                        if (samples_queued == sample_limit - 1'b1) collecting <= 0;
                    end else lost <= 1;
                end else begin
                    window_count <= window_count + 1'b1;
                    sum_i <= next_i; sum_q <= next_q;
                end
            end
        end
    end
endmodule
