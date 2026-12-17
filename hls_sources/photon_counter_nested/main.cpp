#include "main.hpp"

static pi_acc_t integrator_mem = 0;
static dac_data_t last_out = 0;

static dac_data_t saturate_to_dac(pi_acc_t value)
{
#pragma HLS INLINE

  if (value > DAC_MAX)
  {
    return (dac_data_t)DAC_MAX;
  }

  if (value < DAC_MIN)
  {
    return (dac_data_t)DAC_MIN;
  }

  return (dac_data_t)value;
}

// Nested mode uses photodiode request codes. All gain products and the
// previous trim keep 18 fractional bits, including sub-code integral steps.
typedef ap_fixed<48,30> trim_math_t;
typedef ap_fixed<34,16> trim_t;

static bool skip_partial = true;
static bool engaged = false;
static bool first_error = true;
static ap_uint<20> count_sum = 0;
static ap_uint<4> group_index = 0;
static count_error_t previous_error = 0;
static trim_t applied_trim = 0;

static void reset_trim()
{
#pragma HLS INLINE
  skip_partial = true;
  engaged = false;
  first_error = true;
  count_sum = 0;
  group_index = 0;
  previous_error = 0;
  applied_trim = 0;
}

static trim_math_t clip_trim(trim_math_t x, trim_math_t lo, trim_math_t hi)
{
#pragma HLS INLINE
  if (x < lo) return lo;
  if (x > hi) return hi;
  return x;
}

static dac_data_t photon_trim(
    count_t measured, count_error_t error, trim_math_t increment,
    dac_data_t slew, ap_uint<32> config, dac_data_t request, dac_data_t pd_dac)
{
#pragma HLS INLINE
  // These bins are free-running. The first can include pre-trigger photons.
  if (skip_partial) {
    skip_partial = false;
    return 0;
  }

  if (!engaged && config[0]) {  // Mode 3. Mode 2 is gated by the second edge in RTL.
    ap_uint<20> total = count_sum + measured;
    if (config[2] && group_index != 15) {
      group_index++;
      count_sum = total;
    } else {
      group_index = 0;
      count_sum = 0;
      engaged = total > config.range(31,16);
    }
    return 0;  // The qualifying bin is biased by selection.
  }

  if (first_error) {
    first_error = false;
    previous_error = error;
    return 0;  // Bumpless first update. Original photodiode loop keeps running.
  }

  // Incremental PI. Using the applied correction as the state implements
  // tracking anti-windup for both the rate and the request limits.
  previous_error = error;
  trim_math_t step = clip_trim(increment, -(trim_math_t)slew, (trim_math_t)slew);
  if ((pd_dac >= 32767 && step > 0) || (pd_dac <= 0 && step < 0))
    step = 0;

  trim_math_t cap = (ap_uint<13>)config.range(15,3);
  trim_math_t lo = -cap;
  trim_math_t hi = cap;
  if (lo < -(trim_math_t)request) lo = -(trim_math_t)request;
  if (hi > 32767 - request) hi = 32767 - request;
  // Equivalent to limiting the old trim, adding the step and limiting again.
  // Move the changing bounds through the adder to keep the feedback path short.
  trim_math_t lower = clip_trim(lo + step, lo, hi);
  trim_math_t upper = clip_trim(hi + step, lo, hi);
  ap_fixed<35,17> next = applied_trim + (trim_t)step;
  applied_trim = clip_trim(next, lower, upper);
  // Truncate toward zero at the output only. Avoid a negative one-code bias.
  return (dac_data_t)ap_fixed<34,16,AP_TRN_ZERO>(applied_trim).to_int();
}

void photon_counter_controller(
    short loop_en,
    bool shot_active,
    count_t set_point,
    hls::stream<count_t> &counts_in,
    pi_gain_t Kp, pi_gain_t Ki,
    dac_data_t dac_max_slew,
    hls::stream<dac_data_t> &dac_out,
    ap_uint<32> shot_config, dac_data_t nominal_request, dac_data_t pd_dac)
  {
  #pragma HLS PIPELINE II = 1

  #pragma HLS INTERFACE ap_ctrl_none port = return
  #pragma HLS INTERFACE axis port = counts_in
  #pragma HLS INTERFACE axis port = dac_out
  #pragma HLS INTERFACE ap_none port= shot_active
  #pragma HLS INTERFACE s_axilite port = loop_en bundle = ctrl
  #pragma HLS INTERFACE s_axilite port = Kp bundle = ctrl
  #pragma HLS INTERFACE s_axilite port = Ki bundle = ctrl
  #pragma HLS INTERFACE s_axilite port = set_point bundle = ctrl
  #pragma HLS INTERFACE s_axilite port = dac_max_slew bundle = ctrl
  #pragma HLS INTERFACE s_axilite port = return bundle = ctrl

  #pragma HLS INTERFACE ap_none port=shot_config
  #pragma HLS INTERFACE ap_none port=nominal_request
  #pragma HLS INTERFACE ap_none port=pd_dac

  count_t measured_counts;
  bool have_counts = counts_in.read_nb(measured_counts);

  bool servo_active = (loop_en != 0) && (set_point != 0) && shot_active;

  bool nested = shot_config[1];
  if (!servo_active || (nested && (nominal_request <= 0 || dac_max_slew <= 0)))
  {
    reset_trim();
    integrator_mem = 0;
    last_out = 0;
    dac_out.write(0);
    return;
  }

  if (!have_counts)
      return;

  // Share both gain multipliers. Nested mode uses incremental P while
  // standalone mode keeps the original positional P and integral update.
  count_error_t error_counts = (count_error_t)measured_counts - (count_error_t)set_point;
  ap_int<18> p_input = error_counts;
  if (nested) p_input -= previous_error;
  trim_math_t p_term = Kp * p_input;
  trim_math_t i_step = Ki * error_counts;

  if (nested) {
    dac_out.write(photon_trim(measured_counts, error_counts, p_term + i_step, dac_max_slew,
                              shot_config, nominal_request, pd_dac));
    return;
  }

  // Existing standalone PI. No changes to its DAC gain or slew units.
  pi_acc_t prop_term = p_term;
  pi_acc_t candidate = integrator_mem + i_step;
  pi_acc_t int_hi = (pi_acc_t)DAC_MAX - prop_term;
  pi_acc_t int_lo = (pi_acc_t)DAC_MIN - prop_term;

  if (int_hi < 0)
    int_hi = 0;
  if (int_lo > 0)
    int_lo = 0;

  if (candidate > int_hi)
    candidate = int_hi;
  else if (candidate < int_lo)
    candidate = int_lo;

  integrator_mem = candidate;

  dac_data_t requested = saturate_to_dac(prop_term + candidate);
  // Same slew limiter as last + clip(requested - last, -slew, +slew).
  // Compute both limits in parallel. Seventeen bits cover 32767 + 32767.
  ap_int<17> upper = (ap_int<17>)last_out + dac_max_slew;
  ap_int<17> lower = (ap_int<17>)last_out - dac_max_slew;
  dac_data_t next_out = requested;
  if (requested > upper) next_out = upper;
  else if (requested < lower) next_out = lower;

  dac_out.write(set_point == 0 ? (dac_data_t)0 : saturate_to_dac(next_out));
  last_out = next_out;
}
