# EOM sweep on the original STEMlab 125-14 v1.1

Use this package on the original 125-14 v1.1 with the XC7Z010 and a working PYNQ SD image. Extract `EOM_FRA_125_14_v1_1_PYNQ.zip` into its own Jupyter folder. Open `EOM_sweep_v1_1.ipynb`. Its first code cell loads the paired `eom_fra_v1_1.bit` and `eom_fra_v1_1.hwh`.

## First power and phase checks

1. For the electrical check, keep the amplifier disconnected. Tee OUT1 to IN1 and IN2 and select the ±1 V LV jumper range on both. Run the optional 200 kHz loopback cell and look for equal amplitudes and near-zero relative phase. OUT2 is commanded to zero.
2. For the optical measurement, tee OUT1 to the preamp input and IN1. Connect the mixer IF to IN2 and retain one 50 Ω termination on the IF. IN1 and IN2 are high impedance (1 MΩ in parallel with approximately 10 pF). The manufacturer specifies a ±1 V output range into a 50 Ω load on this board. Use the measured IN1 voltage with the preamp connected to set the desired 74 mVpp. The sweep uses this measured voltage to calculate Hz/V. [Original STEMlab specifications](https://redpitaya.readthedocs.io/en/latest/developerGuide/hardware/ORIG_GEN/125-14/top.html#technical-specifications)
3. With the slow frequency lock on and the FALC fast feedback open, set the mixer LO approximately 2 MHz below the beat. The 200 kHz measurement prints IN1 voltage, recovered mixer IF, complex optical frequency response and flags. At the earlier 1.47 MHz/V response, 74 mVpp should produce about 54 kHz peak FM. If the LO is above the beat, set `beat_above_lo=False`.
4. The survey spans 180–400 kHz. For the doublet, select the 204–215 kHz grid and repeat in reverse to check reproducibility. The sweep writes every repeat to CSV. The notebook also plots gain and phase and fits local poles and zeros. For a narrow linewidth Δf, take at least 5–10 points per linewidth and allow about 5/(π Δf) seconds to settle at each new frequency.

## Acquisition and files

Both ADCs sample at 125 MHz. The FPGA filters and decimates by eight and sends simultaneous real IN1/IN2 pairs to DMA at 15.625 MS/s per channel. Python extracts the drive and heterodyne phasors. The CSV stores the complex FM response in Hz/V and phase response in rad/V. Optical phase uses the convention that positive measured IF phase follows increasing physical beat frequency when the LO is below the beat.

The optional long capture writes a raw two-column NPZ and two-channel complex I/Q NPY with timing metadata. A 250 ms capture requires 14.9 MiB for the DMA buffer. The hardware limit is 1.074 s per contiguous capture, subject to available DMA memory.

## Rebuilding from the source project

Run Vivado 2024.1 from a fresh working directory and pass `-mode batch -source /absolute/path/to/red_pitaya_eom_fra/scripts/build_v1_1.tcl`. The script places the matched files in `overlay_v1_1/`. The package includes the build summary and a checksum list. The source project also contains the RTL and the electrical and optical simulation tests.
