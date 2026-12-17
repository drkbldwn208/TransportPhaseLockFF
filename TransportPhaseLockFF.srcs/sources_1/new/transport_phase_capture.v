`timescale 1ns / 1ps

// Passive tap on the eight signed PI errors. Control and status use the same
// 245.76 MHz clock as the data. Trigger is the accepted DMA7 start pulse.
// Control: [31:8] sample count, [0] arm (write 0 then 1 before each shot).
// Status:  [31:8] words queued, [5] bad length, [4] cancelled/retriggered
//          while running, [3] data loss, [2] TLAST sent, [1] busy, [0] armed.
// Reject the entire record on any status[5:3] flag. Wait for S2MM completion
// before reading memory. TLAST here only means the FIFO accepted the packet.
module transport_phase_capture (
    (* X_INTERFACE_PARAMETER = "ASSOCIATED_BUSIF m_axis, ASSOCIATED_RESET rst_n" *)
    input  wire clk,
    (* X_INTERFACE_PARAMETER = "POLARITY ACTIVE_LOW" *)
    input  wire rst_n,
    input  wire trigger,
    input  wire [159:0] error_in,
    input  wire [31:0] control,
    output wire [31:0] status,
    output reg  [31:0] m_axis_tdata,
    output wire [3:0] m_axis_tkeep,
    output reg  m_axis_tvalid,
    input  wire m_axis_tready,
    output reg  m_axis_tlast
);
    // Register the tap before doing any arithmetic on the PI input net.
    // Each sum stage adds one bit. The full eight-lane sum fits in 23 bits.
    reg [159:0] lanes;
    reg signed [20:0] pair_sum [0:3];
    reg signed [21:0] quad_sum [0:1];
    reg signed [22:0] lane_sum;
    reg [3:0] filled;
    integer i;
    always @(posedge clk) begin
        lanes <= error_in;
        for (i = 0; i < 4; i = i+1)
            pair_sum[i] <= $signed(lanes[40*i +: 20]) +
                           $signed(lanes[40*i+20 +: 20]);
        quad_sum[0] <= pair_sum[0] + pair_sum[1];
        quad_sum[1] <= pair_sum[2] + pair_sum[3];
        lane_sum <= quad_sum[0] + quad_sum[1];
        if (!rst_n)
            filled <= 0;
        else
            filled <= {filled[2:0], 1'b1};
    end

    // Three cascaded 32-clock boxcar sums at 245.76 MHz, decimated by 32.
    // Width = 23 + log2(32^3) = 38 bits. Internal overflow cancels in the
    // comb differences so every stage must use the same modular arithmetic.
    // One carry chain per register stage. The integrators run continuously.
    reg signed [37:0] integ1, integ2, integ3;
    always @(posedge clk) begin
        if (!rst_n || !filled[3]) begin
            integ1 <= 0;
            integ2 <= 0;
            integ3 <= 0;
        end else begin
            integ1 <= integ1 + lane_sum;
            integ2 <= integ2 + integ1;
            integ3 <= integ3 + integ2;
        end
    end

    reg arm_last, armed, busy, done, lost, interrupted, bad_length;
    reg [23:0] last_index, queued;
    wire arm = control[0];
    wire new_arm = arm && !arm_last && !busy;
    wire length_valid = |control[31:8];
    wire start = trigger && arm && (armed || (new_arm && length_valid));
    wire sending_last = m_axis_tvalid && m_axis_tlast;
    assign status = {queued, 2'b00, bad_length, interrupted, lost, done, busy, armed};
    assign m_axis_tkeep = 4'hf;

    // Input at n reaches the comb input at n+7. Strobe at trigger + 4,
    // 36, 68, 100, ... to difference integrator samples -3, 29, 61, 93, ...
    // The first three strobes flush the comb history. Sample zero therefore
    // uses exactly input clocks 0..93, centred at 46.5, with no pretrigger data.
    reg [4:0] tick;
    reg [1:0] history;
    wire strobe = busy && !sending_last && tick == 5'd3;
    reg strobe_d1, strobe_d2;
    reg [2:0] sample_valid;
    reg signed [37:0] prev_integ3, prev_comb1, prev_comb2;
    reg signed [37:0] comb1, comb2, comb3;
    always @(posedge clk) begin
        if (!rst_n || !busy) begin
            tick <= 0;
            history <= 0;
            strobe_d1 <= 0;
            strobe_d2 <= 0;
            sample_valid <= 0;
        end else begin
            tick <= tick + 1'b1;
            if (strobe && history != 3)
                history <= history + 1'b1;
            strobe_d1 <= strobe;
            strobe_d2 <= strobe_d1;
            sample_valid <= {sample_valid[1:0], strobe && history == 3};
        end
        if (strobe) begin
            prev_integ3 <= integ3;
            comb1 <= integ3 - prev_integ3;
        end
        if (strobe_d1) begin
            prev_comb1 <= comb1;
            comb2 <= comb1 - prev_comb1;
        end
        if (strobe_d2) begin
            prev_comb2 <= comb2;
            comb3 <= comb2 - prev_comb2;
        end
    end

    // Clearing arm while waiting cancels the shot. Once triggered, always
    // finish the requested packet, even if software disarms or the FIFO fills.
    // Missing samples invalidate the record but cannot stall the transport.
    always @(posedge clk) begin
        if (!rst_n) begin
            arm_last <= 0;
            armed <= 0;
            busy <= 0;
            done <= 0;
            lost <= 0;
            interrupted <= 0;
            bad_length <= 0;
            last_index <= 0;
            queued <= 0;
            m_axis_tvalid <= 0;
            m_axis_tlast <= 0;
            m_axis_tdata <= 0;
        end else begin
            arm_last <= arm;
            if (new_arm) begin
                armed <= length_valid;
                done <= 0;
                lost <= 0;
                interrupted <= 0;
                bad_length <= !length_valid;
                last_index <= control[31:8] - 1'b1;
                queued <= 0;
            end
            if (!arm || start)
                armed <= 0;
            if (start)
                busy <= 1;
            if (busy && (!arm || trigger))
                interrupted <= 1;

            if (m_axis_tvalid && m_axis_tready) begin
                m_axis_tvalid <= 0;
                m_axis_tlast <= 0;
                if (m_axis_tlast) begin
                    busy <= 0;
                    done <= 1;
                end
            end
            if (sample_valid[2]) begin
                if (!m_axis_tvalid || m_axis_tready) begin
                    // Gain 8 * 32^3, discard 6 LSBs. Signed int32 at
                    // 7.68 MS/s, 4096 codes per input LSB, 2^22 per turn.
                    m_axis_tdata <= comb3[37:6];
                    m_axis_tvalid <= 1;
                    m_axis_tlast <= queued == last_index;
                    queued <= queued + 1'b1;
                end else begin
                    lost <= 1;
                end
            end
        end
    end
endmodule
