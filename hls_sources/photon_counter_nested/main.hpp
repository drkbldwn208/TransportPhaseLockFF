#ifndef MAIN_HPP
#define MAIN_HPP

#include <ap_int.h>
#include <ap_fixed.h>
#include <hls_stream.h>

// PL fabric clock. Photon control updates once per valid count bin.
static const double CTRL_SAMPLE_RATE_HZ = 245.76e6;

typedef ap_uint<16> count_t;
typedef ap_int<17> count_error_t;
typedef ap_int<16> dac_data_t;

typedef ap_fixed<40, 24> pi_acc_t;
typedef ap_fixed<28, 10> pi_gain_t;

static const pi_acc_t DAC_MAX = 32767;
static const pi_acc_t DAC_MIN = 0;



// Conservative PI starting point for a plant gain of +1 ADC count / DAC count.
// With error = measured - set_point, a positive plant gain needs negative PI
// gains for negative feedback.
static const pi_gain_t DEFAULT_KP = -0.1;
static const pi_gain_t DEFAULT_KI = -0.0005113269;

void photon_counter_controller(
  short loop_en,
  bool shot_active,
  count_t set_point,
  hls::stream<count_t>& counts_in,
  pi_gain_t Kp, pi_gain_t Ki,
  dac_data_t dac_max_slew,
  hls::stream<dac_data_t>& dac_out,
    ap_uint<32> shot_config, dac_data_t nominal_request, dac_data_t pd_dac
);

#endif // MAIN_HPP
