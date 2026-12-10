# Red Pitaya EOM sweep and two-channel I/Q recorder

For the **original STEMlab 125-14 v1.1**, use the [v1.1 setup and notebook instructions](README_v1_1.md).

## Gen 2

This standalone PYNQ overlay targets the Red Pitaya **STEMlab 125-14 Gen 2, Zynq-7010**, the target in the lab's `SampleAndHold` project. It measures optical beat-frequency modulation relative to the actual voltage entering the EOM preamp. The two inputs share a clock and are recorded simultaneously. Digital downconversion and pole/zero fitting run in Python.

## Run on the board

Extract `EOM_FRA_PYNQ.zip` into a directory on the Red Pitaya. Open **EOM_sweep.ipynb** there. Its first cell loads the paired bitstream and HWH. Both DACs start muted. The notebook includes a single-point check, automated coarse and fine sweeps, plots, a complex fit, and an optional long capture.

| Connection | Function |
|---|---|
| OUT1 → tee → preamp input and IN1 | Sine excitation and measured voltage reference |
| Mixer IF → IN2 | Real heterodyne signal, nominally 2 MHz |
| OUT2 | Zero code |

Bypass the FALC during the actuator measurement, retain the desired slow-lock settings, and put the LO below the physical beat for the notebook's default phase convention. Preserve the mixer IF's existing termination. IN1 and IN2 each have a high-impedance input. Set the two software voltage ranges to match their hardware jumpers. Measured IN1 peak volts define the gain calibration. With 150 peak DAC codes the nominal output is approximately 37 mVpp into 50 Ω or 73 mVpp into high impedance. Compare against the scope and adjust to the intended **74 mVpp at the preamp input**. [Board specifications](https://redpitaya.readthedocs.io/en/latest/developerGuide/hardware/GEN2/125-14_Gen2/top.html)

## Timing and data

- A 32-bit phase accumulator runs at 125 MHz and drives the OUT1 sine. The nominal frequency increment is 0.0291 Hz. Absolute frequency accuracy follows the board oscillator.
- Independent three-stage CIC filters average the two signed 14-bit ADC streams by a factor of eight. The stored rate is **15.625 MS/s per channel**. The two filters have the same delay. Higher-frequency inputs can alias through the CIC stopbands. In the 2 MHz IF, 200 kHz drive configuration the calculated small-signal CIC contribution to the optical FM/drive magnitude is under 0.001 dB.
- One DMA transfer delivers one continuous record of interleaved signed 16-bit ADC counts in the order IN1, IN2. The 26-bit byte counter permits 16,777,215 pairs, or 1.07374176 s. A 250 ms capture uses 14.9 MiB of DMA memory. The maximum depends on contiguous memory available on the running board. Separate transfers have gaps.
- The optional raw NPZ holds an `adc_counts` array of shape `(N, 2)` and JSON metadata. I/Q export writes a memory-mappable complex64 NPY with columns `drive_iq_v` and `mixer_iq_v`. The JSON beside it records both centers, retained bandwidths, volts/count, output sample rate and the time offset of the first retained sample. Nominal ranges use 8192 counts per positive full-scale voltage. The converter and the installed cable and front-end responses can be calibrated independently.
- For the FRA the mixer IF phase is differentiated in time. A Hann-weighted fit at the actual DDS frequency yields its complex FM relative to the IN1 tone. With the convention $x(t)=\mathrm{Re}[X e^{i2\pi f t}]$, $H_\nu=i f H_\phi$. Specifying the opposite beat/LO frequency ordering reverses both transfer functions. A reference-laser response or LO modulation coherent with the drive would also enter the reported beat response.
- The CSV preserves each repeat and its quality flags. It includes real and imaginary Hz/V and rad/V. Clipping on either raw ADC is detected before decimation. A dropped sample aborts the measurement. IF fades, absent drive and inadequate IF bandwidth are flagged. Large phase wander alone is allowed. Use repeat scatter to assess uncertainty, and an independent reverse sweep to assess reproducibility.

## Fitting the actuator

Use the survey through 400 kHz to locate the shoulders, followed by the 204–215 kHz grid. For a narrow mode use at least 5–10 points per observed linewidth and allow about $5/(\pi\Delta f)$ seconds for settling after each retune. The notebook fits conjugate pole/zero factors to the complex data with a local complex background. Check residuals and reverse-sweep stability before choosing a physical notch. Widths are reported as $f_0/Q$. A negative signed zero width gives a right-half-plane zero. Near-cancelling pairs can be poorly identifiable even with a small fit residual.

## Source and verification

The original board projects are references. This directory contains its own board design, constraints, RTL, tests and software. Vivado 2024.1 builds the project from a fresh working directory with `vivado -mode batch -source /absolute/path/to/red_pitaya_eom_fra/scripts/build.tcl`. The board clock and ADC pinout follow the Gen 2 reference design. The DAC adapter uses the AD9767 interleaved clocking, with OUT2 held at zero.

From this source directory run the following checks. The Tek replay runs when the original ALL0027–0043 CSVs and the archived reference fits are available.

```bash
VIVADO_BIN=/path/to/Vivado/2024.1/bin python tests/run_rtl.py
TEK_EOM_TRACES=/path/to/scope/folders python -m pytest -q tests
OPENBLAS_NUM_THREADS=1 MPLBACKEND=Agg python tests/simulate_sweep.py
```

The synthetic sweep includes two known pole/zero pairs, quantized input voltages, phase-independent amplitude modulation, 130 kHz peak unrelated laser FM, converter noise and the two CIC filters. All 81 frequency points passed. The largest simulated gain and phase errors were 0.085% and 0.041°. All four center frequencies and four widths were recovered within 0.4 Hz in this synthetic example. Bench precision must be estimated from real repeats. [Simulation figure](validation/simulated_sweep.png)

The RTL test exercises 4,096 DDS phases, 70,021 simultaneous ADC pairs, backpressure, TLAST, overflow detection, raw ADC near-rail flags, abort and rearm. Host tests cover DMA register sequencing and recovery, CSV checkpointing, muting on interrupt, signed optical phase and long two-channel I/Q export. Replaying the earlier Tek sweep accepted 16 driven records and rejected the zero-drive control. FPGA pin timing and optical gain calibration still require a physical loopback check.
