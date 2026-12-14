# Optical frequency response and Red Pitaya verification

## Sweep verification results

Net rotation in degrees over 195–245 kHz uses the unsmoothed mean of accepted complex responses at each drive frequency. The last two columns give absolute phase error in degrees at individual tones after averaging, using the shortest angle difference. A missing tone prevents reporting an uninterrupted rotation.

| Noise and IF | Model | Accepted records | Frequencies with data | Input rotation | Recovered rotation | Median error | 95th percentile |
|---|---|---:|---:|---:|---:|---:|---:|
| No noise, 2 MHz | signed | 365/365 | 365/365 | -358.8° | -358.8° | 0.000° | 0.001° |
| No noise, 2 MHz | weak | 365/365 | 365/365 | -1.5° | -1.5° | 0.001° | 0.003° |
| No noise, 2 MHz | positive | 365/365 | 365/365 | -2.5° | -2.5° | 0.000° | 0.005° |
| No noise, 2 MHz | mirror | 365/365 | 365/365 | -38.9° | -38.9° | 0.000° | 0.002° |
| Slow lock, 2 MHz | signed | 1460/1460 | 365/365 | -358.8° | -358.5° | 0.646° | 3.203° |
| Slow lock, 2 MHz | weak | 1460/1460 | 365/365 | -1.5° | -1.4° | 1.134° | 6.082° |
| Slow lock, 2 MHz | positive | 1460/1460 | 365/365 | -2.5° | -1.5° | 0.860° | 10.490° |
| Slow lock, 2 MHz | mirror | 1460/1460 | 365/365 | -38.9° | -40.3° | 0.683° | 2.851° |
| Free, 2 MHz | signed | 419/1460 | 264/365 | -358.8° | Incomplete | 1.147° | 4.606° |
| Free, 2 MHz | weak | 445/1460 | 273/365 | -1.5° | Incomplete | 2.427° | 10.439° |
| Free, 2 MHz | positive | 432/1460 | 268/365 | -2.5° | Incomplete | 1.694° | 19.286° |
| Free, 2 MHz | mirror | 422/1460 | 265/365 | -38.9° | Incomplete | 1.229° | 4.608° |
| Free, 3.85 MHz | signed | 1454/1460 | 365/365 | -358.8° | -357.4° | 0.696° | 2.917° |
| Free, 3.85 MHz | weak | 1454/1460 | 365/365 | -1.5° | 0.1° | 1.442° | 7.184° |
| Free, 3.85 MHz | positive | 1454/1460 | 365/365 | -2.5° | -2.1° | 0.946° | 8.836° |
| Free, 3.85 MHz | mirror | 1454/1460 | 365/365 | -38.9° | -38.1° | 0.677° | 3.085° |

At a 2 MHz IF the tracker retains ±1.6 MHz. Free-running trials frequently exceeded this range. The wider test moves the beat to a nominal 3.85 MHz IF and the extractor then retains ±3.08 MHz at the same sample rate. This is a simulated change in the physical LO offset as well as the demodulation frequency.

## Meeting figures

The beat spectrum uses the full 250 ms, 15.36 MS/s complex record with the largest coherent fraction among five captures from December 13, Pacific time. The RFSoC filename contains a UTC timestamp. For complex voltage z = I + iQ, the coherent power fraction at the programmed reference is |mean(z)|² / mean(|z|²). No phase tracking, frequency retuning, detrending or rejection of cycle slips was applied. This is a finite-record relative coherence measurement. It cannot establish either laser’s absolute linewidth.

The plot is a two-sided Welch spectrum of z. A 3 ms Hann window with 50% overlap gives 333.3 Hz bin spacing and 500 Hz equivalent noise bandwidth. Power is in dB relative to the coherent carrier, per 500 Hz bandwidth. The carrier fraction uses the full digitized bandwidth, independently of the displayed span. The unfiltered value is 50.17%. The earlier 50.3% estimate used a 2 MHz analysis low-pass.

The Bode plot shows the open optical response H(f) = beat frequency modulation / preamp input voltage in MHz/V. The slow frequency loop was on. The FALC phase loop was open. OUT2 drove the preamp and IN2, while the mixer IF went to IN1. The optical response excludes the RP feedback feedthrough delay. The horizontal coordinate is linear to resolve the closely spaced resonances. The measured complex transfer was averaged before computing magnitude and phase. Only points with at least three accepted records are displayed. Phase is omitted where the magnitude is below twice the complex standard error. The shaded band is expanded at right. The fit uses the first three repeats between 192 and 251 kHz. The fourth repeat was held out. Its complex RMS discrepancy was 0.213 MHz/V. The fit is restricted to the region where that local model was tested.

## What the FM extractor measures

The physical beat is above the mixer LO. For a known probe frequency f and phasor convention Re[X exp(i 2π f t)], write

    drive(t) = Re[V exp(i 2π f t)]
    IF(t) = A cos(2π f_IF t + φ_noise(t) + Re[H(f) V exp(i 2π f t)/(i f)])

A 1 radian phase oscillation at f hertz gives f hertz of peak FM. The derivative supplies 2π and the conversion from radians per second to hertz removes it.

1. The ADCs sample the real mixer and the preamp drive at 125 MS/s. Both pass through matched third-order CIC decimators, yielding 15.625 MS/s. The reference is the actually sampled voltage.
2. The deployed Python multiplies the IF by a complex oscillator at the nominal IF and filters out the sum image. For a nominal 2 MHz IF the passband extends to ±1.6 MHz. The baseband phasor u still contains frequency drift and the desired driven modulation.
3. At each interval it computes ν[n] = Fs arg(u[n+1] u[n]*)/(2π). This is the interval-average residual frequency. Absolute carrier phase drops out. A fixed oscillator at 2 MHz is sufficient as long as the beat and its sidebands stay in band and the envelope stays resolved.
4. At the interval midpoints it performs Hann-weighted least squares on the frequency series and the measured drive, with a constant, linear drift and sine and cosine at the exact DDS frequency. It corrects the interval sinc and drive midpoint cosine factors, then takes the complex ratio of FM to drive. The phase response comes from this ratio. No across-frequency phase interpolation, fit or unwrap enters the per-tone estimator.
5. Repeats are averaged as complex numbers. The plotted phase follows consecutive changes arg(H[j+1] H[j]*). If H nearly vanishes, even a small complex error can scramble that local angle. A full turn is a property of the frequency response across a sweep. A temporal cycle slip during locking is a separate phenomenon.

## What was simulated

The sweep follows all 365 original drive frequencies between 195 and 245 kHz. Nominal settings are 8 ms per capture, 150 DDS peak codes, about 39.74 mVpp measured drive, 0.18 V peak IF and ±1 V ADC ranges. The IF center includes the measured 15.79 kHz offset relative to its nominal value. RF beat above LO is assumed throughout.

The Verilator test uses the original eom_loop_fra top including the equalizer in bypass, the probe DDS and both CIC paths. The testbench obtains the actual quantized OUT2 waveform. The optical modulation uses its measured fundamental at steady state, including the DDS phase, with the complex gain prescribed at that tone. The experimental 80 ms settling time exceeds 180 times the longest fitted modal lifetime. No sweep history is required under this assumption. The Python generator synthesizes a real cosine with the modulated phase, quantizes both ADC inputs at 125 MS/s and feeds the signed codes back through the RTL. Every frame checks the DDS replay, AXI stream lane packing, TKEEP, TLAST, 125,000-output count and terminal status. The original analyze_block is imported directly and checked against the deployment ZIP by SHA-256.

The test covers the user RTL from converter codes to the AXI stream and the deployed numerical extractor. The converter interfaces, clock jitter, cables, actual ADC/DAC analog response, optical nonlinearities, AM-to-PM conversion, differential latency, DDR, DMA backpressure and PYNQ driver are outside the simulation. Stream ready is held high. This is a digital verification with a simulated optical signal.

## Noise and controls

The RFSoC free-running and both slow-frequency-lock-only records came from December 6. Each I/Q record was recentered before phase differencing, low-passed at 3 MHz to reduce receiver noise, and converted to a frequency-noise series at 3.84 MS/s. The original analysis used 32,768-sample Hann Welch segments. Its one-sided phase PSD is Sν divided by [f sinc(f/Fs)]², where Fs is the original I/Q sample rate and sinc(x) = sin(πx)/(πx). The slow spectra were averaged in linear power. These historical spectra are representative backgrounds. Receiver noise may contribute, especially to the weaker free-running beat.

Independent Gaussian Fourier quadratures generate real 8 ms phase sequences from the measured one-sided spectra. The nonzero bins run from 125 Hz to 1.92 MHz. Random phases and amplitudes change each repeat and drive frequency. We reuse the same random sequence across model variants and across the two free-running IF choices to isolate differences. Low-frequency drift below one bin, isolated dropouts and nonstationary excursions are not represented. The synthetic count of rejected records is a result of this model, not an estimate of an experimentally measured failure rate.

All models start from the local fit of a prompt electro-optic term and damped modes with signed products of electrical and optical overlap. With f, f_j and width B_j in kHz, and τ = 185 ns,

    H(f) = exp(−i 2π 1000 f τ) [G0 + Σ G_j f_j B_j / (f_j² − f² + i B_j f)].

The delay approximates the electrical path in this band. The individual vibrational modes and their signs remain hypotheses. No particular crystal cut, acoustic polarization or mounting geometry is assumed.

- **signed** uses the archived six-mode fit. It predicts a full clockwise turn.
- **weak** holds the poles, prompt term and delay fixed and multiplies all six mechanical coupling products by 0.35. This is an illustrative change that removes the winding.
- **positive** repeats the earlier constrained fit with all mode weights nonnegative. Its fitted response has no winding.
- **mirror** uses the earlier reflected-zero construction. It has exactly the same gain magnitude as the signed response. Reflecting the right-half-plane pair across the imaginary axis removes one turn.
- **null** is a separate conditional test at 11 points near the measured dip. Each measured complex mean is temporarily treated as known input. Forty independent groups of four traces test how reproducibly that assumed trajectory can be recovered. This does not independently establish the true phase at the minimum.

## Reproduction

Run in this folder on a Linux system with Verilator, make, g++, NumPy, SciPy, matplotlib and pandas. The packaged test needs no hardware or network. The bitstream was left untouched.

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export SIM_DIR=$(mktemp -d)
bash build_sim.sh "$SIM_DIR"
python3 replay.py
python3 validate.py main
python3 validate.py null
python3 results.py
python3 stress.py
```

The six trial NPZs contain the raw ADC codes with the mixer first, the DDS waveform, the RTL stream, rates, actual drive and nominal IF frequencies, assumed and recovered responses. Invalid records retain NaN values. Full sweeps save per-record results in main.csv and null.csv. The compact model and spectral inputs are models.csv and spectra.npz. The scripts prepare.py and meeting.py additionally use the original laboratory archive and I/Q recordings to recreate those inputs and meeting figures. They are not required to run the tests.

## Precision at the dip

At 220.625 kHz the complex signal was only 0.050 MHz/V, with a complex standard error of 0.076 MHz/V. The six-mode model has a shallower minimum of 0.270 MHz/V. In the conditional simulation of the measured dip, the median absolute phase error was 22.9° and the 95th percentile was 83.9°. At 220.000 kHz these were 3.6° and 10.3°. All 40 averages preserved the branch of the net angle across the local test interval. The synthetic experiment omits sources of technical noise that can affect the real data.

The four individual experimental traces rotated by −350°, −354°, −356° and −363° over 195–245 kHz. Averaging the complex response at each tone gave −355°. In 2,000 empirical resamples of the four records at each frequency, 1,892 had one clockwise turn, 97 had two and 11 had none. This resampling is a sensitivity check with only four observations per tone. Systematic errors and correlated drift would require separate tests.

For a quick check after extracting the validation archive, change into ILAData/eom_meeting_20261214 and run the build and replay commands above. The two free-running 2 MHz examples are deliberately retained with the sideband-coverage rejection flag. The corresponding wide-IF and slow-lock examples pass. The hardware was never accessed.
