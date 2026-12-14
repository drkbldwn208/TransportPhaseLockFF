# EOM optical ringdown on the original Red Pitaya 125-14 v1.1

The board applies a phase-repeatable sine burst to OUT2 and records the optical mixer IF and a physical voltage pickoff on the same clock. The test asks whether optical frequency modulation persists after the **loaded** electrical output has stopped. A mode near 219.36 kHz would have an amplitude lifetime of roughly 420 µs in the current model. The mode near 212.92 kHz would decay in roughly 104 µs. These are predictions to test.

## Bench connections

The four connectors have the same functions as the combo EOM FRA. IN1 continuously feeds the OUT1 equalizer, OUT2 supplies the probe, and both ADCs are recorded. The default below reproduces the December 10–11 optical sweeps. Open the fast feedback and retain the slow frequency lock.

| Connector | Signal |
|---|---|
| OUT2 | Burst to the preamp → intermediate amplifier → EOM, with the EOM connected |
| IN1 | Optical mixer IF, LO nominally 2 MHz below beat. Retain the usual IF termination |
| IN2 | Tee of the low-voltage drive to the preamp for the first run. For the decisive second run, monitor the **loaded amplifier output** through a calibrated, adequately rated attenuating probe/pickoff within the selected ADC input range |
| OUT1 | The usual FALC INV input. Open the fast path so OUT2 drives the preamp directly |

In the notebook, leave `mixer_input = 1` for this geometry. The IN2 pickoff defines the voltage unit for the reported tuning coefficient. For an attenuator with voltage ratio V_IN2 / V_loaded, multiply the reported Hz/V_IN2 by that ratio to obtain Hz/V_loaded. Check probe compensation and bandwidth if comparing decay or phase at two reference planes. The high-voltage amplifier output requires suitable attenuation and a voltage-rated probe before connection to this board.

**Optical burst through OUT1.** The combo FRA also supports OUT2 → IN1, OUT1 → preamp, and mixer IF → IN2. Choose `mixer_input = 2` with that wiring. Select `bypass` for the matched delay or `filter` to include the IIR in the driven response. The result is Hz per volt measured at IN1, upstream of OUT1. Any IIR ringing can then excite the EOM after the OUT2 burst ends.

**Closed-loop injection.** Restore the LO to the optical beat, connect mixer IF → IN1, OUT1 → FALC INV, and FALC MAIN → preamp. Tee OUT2 to the free FALC input and IN2. In this configuration the receiver records the residual mixer voltage and injected voltage. For a closed-loop transient, inspect those two raw time series. The notebook's optical FM fit requires a detuned, oscillating IF.

## Run the test

Extract the complete deployment ZIP into a dedicated Jupyter directory. Run `EOM_ringdown.ipynb` there. The first code cell programs the board with `overlay/eom_ringdown.bit` and its paired HWH. On reset both DAC outputs are muted. The settings cell selects `bypass` on OUT1. Through-path modes are `mute`, `bypass`, and `filter`, selected by `ringdown.set_mode(ol, mode)` and read back by `ringdown.read_mode(ol)`. Select a mode with fast feedback open. Matched bypass has 10 clocks of digital delay (80 ns at 125 MHz) plus the external converter delays. The equalizer runs between shots and during recorder disarm or a DMA abort.

The initial settings are 0.2 ms quiet, 2 ms on, 2 ms off, sixteen repetitions at each of the two frequencies, and 150 peak DAC codes. This acquisition is 65,625 simultaneous ADC pairs (262,500 bytes per shot) at 15.625 MS/s. The notebook prints measured drive mVpp, optical IF peak amplitude and validity fraction. Choose a pickoff and jumper scale that resolve the applied voltage. Each NPZ stores physical IN1 then IN2 in `adc_pairs` as int16. The `metadata_json` includes wiring role, mixer input, both physical jumper ranges and rail flags, OUT1 mode at acquisition, sticky equalizer clipping, and the gate-off index. Records saved before the equalizer revision assume mixer on IN1.

Time zero in the plots is the programmed gate boundary. The 3-stage /8 CIC runs continuously on both 125 MS/s ADC lanes. The DDS digital gate and filtered ADC sample aperture differ by about 156 ns before converter/cabling delays. The recorded drive edge checks the actual analog timing. Repetitions have a fixed DDS phase. The timing of the Python loop between repetitions is immaterial if the system has settled before the next burst. With much longer measured tails, extend the post-burst quiet interval.

## Interpretation

For each shot, `ringdown_analysis.py` recovers the signed optical beat frequency from successive complex IF phases, and fits local sine and cosine components at the drive frequency in four-cycle time bins. It also fits DC and linear drift in every bin. The helper removes the arbitrary IF phase and references the optical result to the **measured late-burst complex drive voltage**. It averages signed complex phasors over shots before calculating magnitudes. A nominal 2 MHz IF needs room for both modulation sidebands and drift during the shot. If the physical LO is above the beat, set `beat_above_lo=False`.

The notebook plots the electrical and optical envelopes on the same relative on-burst scale, the signed optical in-phase and quadrature outputs in kHz per volt at the pickoff, and both fitted quadratures after turn-off. The reported one-mode fit is
`background + A exp(−t/τ + i 2π (f_mode−f_drive)t)`. It reports the amplitude lifetime, mode frequency, and leave-one-shot-out standard errors. Check the pre-burst signal, electrical tail, fit residual and stability under moving the fit window. A persistent response on the amplifier-input pickoff alone cannot exclude amplifier ringing downstream. A mode can also beat against its neighbors; a single exponential then yields a window-dependent time constant. For the 208–210 kHz doublet, repeat separately at each fitted peak and inspect signed quadratures before interpreting any one-mode decay.

ADC rail flags invalidate a shot's optical result. Fades or excess IF detuning invalidate the affected time bins. DMA errors, FIFO overflow or byte-count mismatch abort the capture and disarm OUT2. `valid_count` gives the number of accepted shots per time bin. A weak tail or an unresolved lifetime is labeled by the fit. An empty detector input can contribute noise without useful phase; verify the IF level and the repeat-to-repeat floor. A below-floor single-mode fit does not establish a mechanical lifetime.

## Software and hardware handoff

`ringdown.capture(ol, frequency_hz, amplitude_codes, pre_s=..., burst_s=..., post_s=...)` performs one software-triggered shot. Channel 1 of `rd_tone` stores the 32-bit frequency word and channel 2 stores the unsigned 13-bit peak amplitude. `rd_window` holds pre and burst counts, and `rd_length` holds the total, in 64 ns units. `rd_control` channel 1 arms on a low-to-high transition after the receive DMA is prepared, and clears on disarm. Channel 2 reads hardware ID 0x52440200 plus bit 0 done, bit 1 busy, bit 2 overflow, bit 3 IN1 rail, and bit 4 IN2 rail. `rd_dma` S2MM receives 32-bit words (IN1 in the low 16 bits). The 26-bit DMA byte count permits at most 16,777,215 pairs, subject to contiguous memory on the board. The notebook holds only one DMA allocation at a time.

The helper locates `eq_control` by name in the overlay HWH. Channel 1 selects mute (0), bypass (1), or filter (2). In channel 2 (offset `0x08`), bit 3 identifies the routing, bits 2–1 echo the selected mode, and bit 0 latches output clipping until mute/reset.

From the source tree, run `python3 -m pytest -q tests/test_ringdown.py` for randomized IF-phase optical replay and DMA control tests. The RTL test is in `tests/`. The FPGA build script and RTL are in this project directory, and reference the existing v1.1 converter sources in the adjacent project. Post-route and utilization reports ship in `overlay/`. The board connections and analog response still require an experimental check.
