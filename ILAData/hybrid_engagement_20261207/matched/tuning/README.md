# Can a FALC integrator extend captures?

The calculation uses the first 136.5 ms of each prior FPGA frequency-lock-only I/Q record as a disturbance to the simulated EOM. The mixer has 0.19 V peak fringe amplitude and the EOM tunes by 0.93 MHz/V. The feedback polarity restores the phase at the chosen zero crossing. The actuator is flat apart from a variable pure delay. An illustrative ±0.8 V clip at the Sirah input, equivalent to ±744 kHz, limits every setting. This limit and the total delay require measurement. The slow-loop trajectory is replayed as recorded. Slow/fast interaction and mechanical resonances are omitted.

The proportional term is measured in V/V from mixer IF to amplifier input. The finite integrator multiplies the high-frequency P gain by (s + 2πfz)/(s + 2πfp). The “fast shelf” uses fp = 3 kHz and fz = 37 kHz from the reported fast-integrator switch 9. The “slow shelf” uses 24 Hz and 1.4 kHz. Each trial starts with zero residual phase and integrator state and discards the first 1.30 ms. The results describe sustained tracking and slips under the assumed disturbance. There is no FALC startup ramp or reset transient in this model.

![Simulated tracking as total delay varies](fast_settings.png)

For an illustrative total delay of 0.6 µs, the 3–37 kHz shelf with P = 1.4 V/V reduced full windings from 8,888/s to zero with the quieter forcing, and from 95,444/s to 11,040/s with the noisier forcing, relative to P = 1.8 V/V alone. In the same cases the fraction of 100 µs windows spanning less than π rad increased from 7.2% to 25.1% and from 1.0% to 12.8%. Windows spanning less than π/2 rad remained essentially absent. These results illustrate a way to extend phase trapping while maintaining substantial residual phase noise. They give no guarantee of tight 1 ms lock on the bench.

The 3–37 kHz shelf increases gain by 11.3 dB at 10 kHz, and by only 0.14 dB at 207 kHz, where it adds about 9° lag. A gain reduction from 1.8 to 1.4 V/V reduces the high-frequency plateau by 2.2 dB. The combined change increases gain at 10 kHz by about 9 dB. More assumed delay degrades tracking and can cause ringing. A real output limit lower than ±0.8 V can also remove the predicted improvement.

[Source](compare_fast_settings.py) · [All numerical results and settings](fast_settings.csv)
