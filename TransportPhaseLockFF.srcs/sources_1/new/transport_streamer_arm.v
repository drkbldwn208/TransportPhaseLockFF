`timescale 1ns / 1ps

// One software arm admits one debounced trigger pulse to the DMA7 streamer.
module transport_streamer_arm (
    input  wire clk,
    input  wire rst_n,
    input  wire gpio_clk,
    input  wire gpio_arm,
    input  wire trigger,
    input  wire streamer_active,
    output wire start,
    output wire gpio_done
);
    wire arm_sync;
    reg arm_last;
    reg active_last;
    reg armed;
    reg done;

    // Both signals crossing clock domains are registered, persistent levels.
    xpm_cdc_single #(
        .DEST_SYNC_FF(2), .INIT_SYNC_FF(1), .SRC_INPUT_REG(0)
    ) arm_cdc (
        .src_clk(gpio_clk), .src_in(gpio_arm),
        .dest_clk(clk), .dest_out(arm_sync)
    );

    xpm_cdc_single #(
        .DEST_SYNC_FF(2), .INIT_SYNC_FF(1), .SRC_INPUT_REG(0)
    ) done_cdc (
        .src_clk(clk), .src_in(done),
        .dest_clk(gpio_clk), .dest_out(gpio_done)
    );

    // Preserve the existing trigger clock edge when armed.
    assign start = armed && arm_sync && trigger;

    always @(posedge clk) begin
        if (!rst_n) begin
            arm_last <= 1'b0;
            active_last <= 1'b0;
            armed <= 1'b0;
            done <= 1'b0;
        end else begin
            arm_last <= arm_sync;
            active_last <= streamer_active;

            // Software writes 0 then 1 between shots. A falling arm cancels
            // a pending trigger. A shot already in progress runs to completion.
            if (!arm_sync || start)
                armed <= 1'b0;

            // The streamer remains active through input stalls and the final
            // dwell, even if the DMA has already delivered its last word.
            if (active_last && !streamer_active)
                done <= 1'b1;

            if (arm_sync && !arm_last && !streamer_active && !active_last) begin
                armed <= 1'b1;
                done <= 1'b0;
            end
        end
    end
endmodule
