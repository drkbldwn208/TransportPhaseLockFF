// Adapter for the AMD CORDIC model shipped with this project's generated IP.
// Raw signed ADC input codes in; raw signed 12-bit scaled-radian phase codes out.
// This is an analysis helper, not FPGA source.
#include "cordic_v6_0_bitacc_cmodel.h"
#include <cstddef>
#include <cstdio>

static void message(void*, int error, const char* text)
{
    std::fprintf(stderr, "CORDIC model [%d]: %s\n", error, text);
}

extern "C" int transport_atan(const double* i_codes, const double* q_codes,
                               double* phase_codes, size_t samples)
{
    xip_cordic_v6_0_config config;
    xip_cordic_v6_0_default_config(&config);
    config.name = "transport_phase_audit";
    config.CordicFunction = XIP_CORDIC_V6_0_F_ATAN;
    config.CoarseRotate = 1;
    config.DataFormat = XIP_CORDIC_V6_0_FORMAT_SIG_FRAC;
    config.PhaseFormat = XIP_CORDIC_V6_0_FORMAT_SCA;
    config.InputWidth = 16;
    config.OutputWidth = 12;
    config.Iterations = 0;
    config.Precision = 0;
    config.RoundMode = XIP_CORDIC_V6_0_ROUND_TRUNCATE;
    config.ScaleComp = XIP_CORDIC_V6_0_SCALE_NONE;
    config.debug = 0;
    auto* model = xip_cordic_v6_0_create(&config, message, nullptr);
    if (!model) return -1;

    auto* input = xip_array_complex_create();
    xip_array_complex_reserve_dim(input, 1);
    input->dim_size = 1;
    input->dim[0] = samples;
    input->data_size = samples;
    xip_array_complex_reserve_data(input, samples);
    for (size_t k = 0; k < samples; ++k) {
        input->data[k].re = i_codes[k];
        input->data[k].im = q_codes[k];
    }

    auto* output = xip_array_real_create();
    xip_array_real_reserve_dim(output, 1);
    output->dim_size = 1;
    output->dim[0] = samples;
    output->data_size = samples;
    xip_array_real_reserve_data(output, samples);
    int status = xip_cordic_v6_0_atan(model, input, output, samples);
    for (size_t k = 0; k < samples; ++k) phase_codes[k] = output->data[k];
    xip_array_complex_destroy(input);
    xip_array_real_destroy(output);
    xip_cordic_v6_0_destroy(model);
    return status;
}
