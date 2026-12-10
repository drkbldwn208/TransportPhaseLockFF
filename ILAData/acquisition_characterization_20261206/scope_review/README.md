# What the old scope records establish about acquisition

This is a review of archived analysis, plus an explicitly idealized calculation.
The original USB scope files were not mounted during this review. Numerical
measurements below come from the existing `hybrid_capture_20261206/metrics.json`
and `hybrid_capture_20261205/metrics.json`, which retain original-file SHA256s.
No RTL, notebook, hardware setting, or original data was changed.

A search of Downloads, Desktop, /tmp, other home directories, and the separate
RFSoC-data drive found no matching originals. Same-named ALL0022–24 files in
`RedPitayaFALCMon/data/pdh_scope_traces` are different November 11 measurements:
their hashes differ and ALL0023 has 4 µs rather than 40 ns sampling. They were
excluded. Therefore no new numerical phase derivative or CH1 correlation is
claimed from the archived PNGs.

## Observed behavior

ALL0022–24: 25 MS/s, 2500 samples, 100 µs per capture. CH3 is mixer IF; CH4 is
FALC MON. CH3 RMS about its mean is 75–94 mV and the excursions are roughly
±0.16 V. MON RMS is 0.264–0.309 V, with extrema ±0.8 V. MON is quantized at
0.2 V in these saved scope traces, so its visible steps are not evidence of
electronic DAC steps. Mixer features occur near 180, 730, and 370 kHz in the
three records. These are voltage-spectral features, not measured frequency
excursion amplitudes or proven loop resonances.

MON is approximately `3 × mixer_IF(t − 120 ns) + 50 mV`, with residual RMS
about 0.143 V and R²=0.70–0.79. This matches the stated flat-gain/P setting.
The correlation delay is NOT the complete loop delay. In particular it omits
the Sirah amplifier, EOM/laser response, optical path and detector effects.
The fast content also reaches compensation output CH2; this alone does not
establish fast mechanical response of the piezo.

These three records do not show a sustained ±0.8 V hard plateau. Mixer extrema
are naturally bounded by its sine response. Hidden amplifier/actuator clipping
remains possible, but neither clipping nor insufficient EOM throw is established.
Single mixer quadrature cannot determine signed frequency or unique unwrapped
phase, so the older scopes cannot prove that a 1 MHz error went uncorrected.

ALL0016–21 do show long MON plateaus near −4.2 V, occupying approximately
55–96% of the record. However those records run at only 10–100 kS/s and cannot
reconstruct the MHz-scale phase motion. Their CH3 probe setting is 10 rather
than 1; old/new mixer voltage calibration should not be compared blindly.

## Relating the measured EOM gain to these traces

Let `Kν` be the end-to-end tuning gain in Hz/V, referred to the same voltage
node used for MON or the injected test tone. Do not substitute gain measured
at a different node or with a different amplifier gain. The old P-only scopes
suggest a useful sinusoidal correction amplitude of approximately

    V_MON,peak ≈ 3 × 0.16 V ≈ 0.48 V.
    F_Hz ≈ |Kν| × 0.48 V.

Thus holding a 1 MHz constant offset with those old P settings requires roughly
`|Kν| > 2.1 MHz/V` referred to MON, before allowing margin for disturbances.
This is conditional on MON representing the actual tested drive and on the
same analog gain configuration. The observed ±0.8 V extrema do not establish
the maximum permitted drive. The user confirms X-box setting 22.7 was the same
for all new modulation records; that software setting is not itself a measured
physical voltage gain. Actual generator-loaded voltage remains unconfirmed.

The required actuator voltage for an excursion is `Δν/|Kν|`. If that voltage
must be reached in time t, the average required slew is `Δν/(|Kν| t)`. These
are necessary authority/slew checks, not sufficient stability criteria.

## Why a phase wrap is not itself a controller fault

Define phase error so that positive actuator feedback reduces it. For an ideal
sinusoidal mixer, a flat P controller, and a frequency actuator with no delay,

    dφ/dt = 2π [Δν − F sin(φ)],
    F = |Kν| × G_P × V_mixer,peak.

There is a stable equilibrium only when `|Δν| < F`; its phase is
`asin(Δν/F)`. The local restoring bandwidth in Hz is
`F cos(φ*) = sqrt(F² − Δν²)`, so it becomes small near the boundary. At zero
offset the ideal open-loop crossover is F. In this ideal first-order model,
the existence/hold and acquisition range coincide apart from the unstable
equilibrium. Real actuator poles, delay, integral state, limits and noise can
make acquisition considerably harder than maintaining a previously acquired
lock. Do not use the ideal F as a measured pull-in specification.

The analog mixer output is continuous and 2π-periodic. Crossing 2π does not
reset or kick it. Continuing phase rotations show that the system has not
trapped the phase; they are a consequence of acquisition failure, not an
additional digital-wrap transient as in the old FPGA phase sawtooth output.

The user's intuitive time comparison is still useful: at 1 MHz residual
detuning a full turn takes 1 µs and a quarter turn 0.25 µs. It is demanding to
capture this with an actuator whose response is only good to a few hundred
kHz. The correction need not obey a universal one-turn deadline; acquisition
can slip cycles and subsequently trap. What matters is a sufficiently large
stable restoring response and a sufficiently slow sweep through its basin.

For a phase integrator plus a *pure assumed* delay τ, P-only phase margin is
`90° − 360° f_c τ`. A 45° margin requires `f_c < 1/(8τ)`. For example 100 ns
allows 1.25 MHz, while 300 ns allows 417 kHz. The 120 ns IF-to-MON correlation
must not be inserted as measured τ. Added poles worsen the margin; lead can
improve it. A PI controller can hold a DC actuator correction independently
of its P gain, but its integral state and anti-windup affect acquisition.

`ideal_phase_capture.py` generates `ideal_phase_capture.png`: noise-free
1 MHz detuning with three F values, and the conditional delay bound. These
are explanatory models, not a fit or prediction for the current laser.

## Paper comparison and minimal practical implications

Figure 3 of Müller et al., https://arxiv.org/pdf/physics/0507187, shows the slow
controller taking the intermediate PI output before coupling capacitor C4.
Interpreting C4=2.2 µF and the following load ≈500 Ω gives about 145 Hz.
The paper also uses a high-voltage intermediate EOM path and a separate fast
RF path, with an overall reported bandwidth around 10 MHz. Its large steps
were applied while already locked, not a demonstration of free-running capture.

At 145 Hz, the capacitor changes a voltage step by only about 0.9% in 10 µs.
With the user's 10 kΩ Sirah input, 100 nF gives approximately 159 Hz; 15 nF
gives approximately 1.06 kHz. Neither substitutes for fast correction authority.
The slow pickoff must stay before the capacitor. A ramping PI output passes a
nonzero sustained signal through the capacitor and can still reach a rail.

Now that direct piezo control is available, distinguish it from the previous
external error input: a ±5 V full scale alone does not identify which node is
being driven or whether an internal integrator remains. Characterize the
actual command-to-frequency path. A direct-input slow controller should hold
its last piezo voltage during EOM capture, rather than force the voltage to
zero; the original error-input mute did not guarantee such a hold.

Suggested sequence: stabilize the optical operating condition; measure the
actual drive-referred EOM authority; bring the residual frequency distribution
well within that stable authority using the frequency loop/direct piezo;
temporarily hold the direct piezo command; try EOM capture with controlled
low-frequency gain and modest P; then enable slow MON centering only after a
real bounded-phase interval. If the phase does not trap while the piezo is
held, tune or improve the EOM path before adding another offload integrator.
Holding a piezo command is an experiment, not a guarantee of a quiet laser.

The acquisition monitor should use I/Q amplitude validity and unwrapped-phase
motion, with a dwell requirement. Mixer voltage near zero by itself is
insufficient: an unlocked beat crosses zero every cycle. A narrow coherent
spike is also insufficient to guarantee a phase-slip-free time interval.

## Scope phase-derivative analysis once the original files are available

For `V(t)=V0+A sin φ(t)`, with locally constant calibrated A and V0, away from
the fringe extrema,

    |ν(t)| = |dV/dt| / [2π sqrt(A² − (V−V0)²)].

At a zero crossing this simplifies to `|dV/dt|/(2πA)`. Compare crossing slopes
with same-direction crossing intervals as an independent check. Exclude
extrema (e.g. |V−V0|>0.8 A), low envelope, unresolved periods and rapidly changing
amplitude. Differentiation amplifies the stored 8 mV scope quantization; report
dependence on a short smoothing window. Hilbert analytic phase can estimate
fringe rate on resolved, locally monocomponent intervals, but is not a general
signed optical phase reconstruction from one real mixer signal.

Compare to CH1 only after applying the known FPGA estimator aperture/update
response, checking the actual DAC volts/Hz and analog zero. A 4.167 µs aperture
attenuates fast frequency motion and the held output is not an instantaneous
frequency trace. CH1 has 4 mV quantization, potentially a large detuning step
at output gain 0.05. Do not invent a correlation coefficient from PNGs, and do
not interpret the absolute fringe rate as signed frequency through reversals.
