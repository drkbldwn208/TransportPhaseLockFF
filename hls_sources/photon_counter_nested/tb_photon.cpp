#include "main.hpp"
#include <cassert>
#include <cstdio>

static hls::stream<count_t> counts_in;
static hls::stream<dac_data_t> dac_out;
static unsigned config_word = 0;
static const int no_update = -99999;

// A negative count argument represents a clock with no completed bin.
static int cycle(int counts, bool active = true, int request = 2000, int pd_dac = 1000,
                 double kp = -8, double ki = -2, int slew = 41)
{
  if (counts >= 0) counts_in.write(counts);
  const int target = 2;
  photon_counter_controller(1, active, target, counts_in, kp, ki, slew, dac_out,
                            config_word, request, pd_dac);
  assert(counts_in.empty());
  return dac_out.empty() ? no_update : dac_out.read().to_int();
}

int main()
{
  // Mode 2. Neither the straddling bin nor the first complete bin may step the pump.
  config_word = (12u << 3) | 2u;
  assert(cycle(0, false) == 0);
  assert(cycle(65535) == 0);
  assert(cycle(0) == 0);
  assert(cycle(-1) == no_update);
  for (int trim : {4, 8, 12, 12, 12}) assert(cycle(0) == trim);
  assert(cycle(3) == -12);  // Immediate reversal after reaching the trim limit
  assert(cycle(3, false) == 0);

  // Mode 3, summed qualification. Exactly 24 fails, then 25 passes.
  config_word = (24u << 16) | (8u << 3) | 7u;
  assert(cycle(65535) == 0);
  for (int i=0; i<16; ++i) assert(cycle(i < 8 ? 1 : 2) == 0);
  for (int i=0; i<16; ++i) assert(cycle(i < 7 ? 1 : 2) == 0);
  assert(cycle(2) == 0);
  assert(cycle(0) == 8);
  assert(cycle(0, true, 0) == 0);  // Zero ramp request resets the controller

  // Mode 3, single-bin qualification. It stays engaged after a subsequent low bin.
  config_word = (3u << 16) | (100u << 3) | 3u;
  assert(cycle(9) == 0);
  for (int i=0; i<5; ++i) assert(cycle(3) == 0);
  assert(cycle(4) == 0);
  assert(cycle(2) == 0);
  assert(cycle(4) == -20);
  assert(cycle(4, true, 2000, 0) == -20);      // PD low, block downward drive
  assert(cycle(0, true, 2000, 32767) == -20);  // PD high, block upward drive
  assert(cycle(0, false) == 0);

  // Limit the increment to three codes per bin with a strong integral term.
  config_word = (100u << 3) | 2u;
  assert(cycle(0) == 0 && cycle(0) == 0);
  for (int i=1; i<=8; ++i) assert(cycle(0, true, 2000, 1000, 0, -100, 3) == 3*i);
  assert(cycle(3, true, 2000, 1000, 0, -100, 3) == 21);
  assert(cycle(0, true, 32766) == 1);
  assert(cycle(65535, true, 3) == -3);
  assert(cycle(0, false) == 0);

  // Preserve signed sub-code integral steps while rounding the output toward zero.
  assert(cycle(2) == 0 && cycle(2) == 0);
  for (int i=1; i<=8; ++i) assert(cycle(3, true, 2000, 1000, 0, -0.25) == -(i/4));
  assert(cycle(0, false) == 0);

  // Original standalone direct DAC mode
  config_word = 1;
  assert(cycle(0) == 20 && cycle(0) == 24);
  assert(cycle(0, false) == 0);
  puts("PASS photon algorithm");
}
