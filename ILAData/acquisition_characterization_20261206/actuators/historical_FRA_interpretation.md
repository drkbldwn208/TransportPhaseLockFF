# What the earlier laser FRA can infer about EOM authority

Relevant data: `exports/fra_export_2026-10-23/data/closed_loop/laser_loop_20261014_053953.csv`.
This is the optical laser loop on ADC224/3 using 4× phase gain (/40), both analog
branches, IIR bypassed. It is not the 85→170 MHz transport PLL measurement. The
June 28 transport transfer-function CSV must not be used for this inference.

The saved error E and total injected drive U satisfy L = -E/U. The phase
readout has K_phi = 260.76045 DAC codes/rad. Hence the laser frequency change
per injected DAC-command code, including the downstream controllers, is

    P_frequency(f) = -j f L(f) / H_phase(f)

with f in Hz and H_phase in DAC codes/rad. There is **no extra 2 pi**: frequency
in Hz is (1/2pi) times the time derivative of phase in radians, so the factors
cancel in the Fourier derivative. H_phase includes the ideal detector gain
and the 61.035 ns processing after the IQ tap. Converter/receiver delay remains
in this effective plant; alternative removal of the approximate 250 ns total
electronics delay changes phase, not the magnitude below.

Assuming the old analog shared error input spanned 2 Vpp for 65536 DAC codes,
K_phi = 0.00795778 V/rad. The reliable measured points then imply:

| Frequency | |L| | Effective frequency gain |
|---:|---:|---:|
| 9.200 kHz | 8.979 | 10.38 MHz/V |
| 18.925 kHz | 3.532 | 8.40 MHz/V |
| 46.626 kHz | 0.9343 | 5.47 MHz/V |
| 95.916 kHz | 0.3422 | 4.12 MHz/V |

At the interpolated 44.73 kHz crossover, this is about 5.62 MHz/V. All these
voltages refer to the **common error signal feeding the old analog controllers**,
not the EOM amplifier input or EOM electrodes. Actual values scale as
2 V / (actual full DAC-command span in volts at that plane). The loopback
normalization does not independently establish this voltage calibration.

## What cannot be inferred

Let C_E be the old FALC transfer from common error voltage to EOM-driver input,
K_E the driver+EOM frequency response, C_P the old piezo-controller response,
and K_P its piezo frequency response. Then this measurement constrains

    P_frequency = C_E K_E + C_P K_P

with signs and phase included. Recovering the EOM would require

    K_E = (P_frequency - C_P K_P) / C_E.

The new direct piezo magnitude at 500 Hz gives neither the old C_P nor K_P at
50–100 kHz, nor their phases. It therefore cannot be simply subtracted from
the old FRA. Low-frequency old FRA points are also unreliable below about
5.36 kHz, so they do not supply a useful DC tuning gain.

If piezo response is negligible near 50–100 kHz, the effective response there
is approximately FALC × EOM. Measuring the old FALC magnitude at the same
settings would then give a conditional EOM magnitude without needing absolute
phase. For example the 46.6 kHz point constrains |C_E K_E|≈5.47 MHz/V; it does
not by itself determine either factor. Current flat-gain FALC settings differ
from the older filtered controller. The old response does establish that the
combined system previously had substantial effective frequency authority;
it does not calibrate today's direct modulation path or maximum voltage range.

The current missing 50 kHz test tone should therefore prompt a wiring/enable/
delivered-voltage check, not a conclusion that the EOM has negligible physical
authority. A modest off/on EOM drive at the measured Sirah input is the shortest
way to close this uncertainty. Check actual peak-to-peak voltage with the
normal load and do not assume the generator's 50 ohm display is delivered.

`recover_historical_plant.py` and its CSV/figure reproduce the conditional
conversion. No raw measurement was changed or relabeled as an EOM-only FRA.
