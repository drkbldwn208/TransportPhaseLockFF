// Replay the same 125 MHz probe and ADC pair on the combo FRA top.
// With no input frames, dump the actual OUT2 DDS waveform for the optical model.
// Otherwise check the drive, TLAST, DMA length and status on every acquisition.
#include "Veom_loop_fra.h"
#include "verilated.h"
#include <cstdint>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <vector>

static void tick(Veom_loop_fra &rp) {
    rp.clk = 0;
    rp.eval();
    rp.clk = 1;
    rp.eval();
}

int main(int argc, char **argv) {
    if (argc != 4) return 1;
    const int samples = std::atoi(argv[2]);
    const int frames = std::atoi(argv[3]);
    const int lead = 80;
    const int cycles = 8 * samples + lead + 16;
    Veom_loop_fra rp;
    rp.mode = 1;
    rp.fcw = std::strtoul(argv[1], nullptr, 10);
    rp.amplitude = 150;
    rp.sample_count = samples;
    rp.m_axis_tready = 1;
    std::vector<int16_t> drive(cycles);
    std::vector<uint32_t> inputs(cycles), outputs(samples);
    for (int trial = 0; trial < (frames ? frames : 1); ++trial) {
        if (frames && std::fread(inputs.data(), 4, cycles, stdin) != size_t(cycles)) return 2;
        rp.rst_n = 0;
        rp.arm = 0;
        rp.adc_data = 0;
        for (int j = 0; j < 8; ++j) tick(rp);
        rp.rst_n = 1;
        int n = 0;
        for (int i = 0; i < cycles; ++i) {
            rp.arm = i >= lead;
            rp.adc_data = inputs[i];
            // OUT2 before the rising edge that samples IN1 and IN2.
            drive[i] = int16_t(rp.dac_data >> 16);
            if (frames && int16_t(inputs[i] >> 16) != std::lround(drive[i]*1.086)) return 3;
            if (rp.m_axis_tvalid) {
                if (n >= samples || rp.m_axis_tkeep != 15 || bool(rp.m_axis_tlast) != (n == samples-1)) return 4;
                outputs[n++] = rp.m_axis_tdata;
            }
            tick(rp);
        }
        if (n != samples || rp.status != 1 || (rp.eq_status >> 1) != 5) return 5;
        if (frames) std::fwrite(outputs.data(), 4, n, stdout);
        else std::fwrite(drive.data(), 2, cycles, stdout);
    }
    rp.final();
}
