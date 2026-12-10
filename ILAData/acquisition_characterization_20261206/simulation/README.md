# Conditional phase-capture and actuator-sharing simulations

These simulations explain which physical measurements are still needed. They
are **not a fitted model of the Sirah EOM/FALC chain**, and do not establish its
capture range, stable gain, bandwidth, or phase margin. All files in this folder
are new analysis artifacts; no RTL, instrument settings, or notebook is changed.

## What is measured and what is assumed

- The D=2, 500 Hz direct fast-piezo experiment gives about 1.207 MHz peak
  frequency modulation for a generator displaying 100 mVpp. This corresponds
  to **24.1 MHz/V if the delivered voltage was 100 mVpp**, or **12.1 MHz/V if an
  unterminated high-impedance input actually received 200 mVpp**. The coefficient
  is measured near 500 Hz, not DC. Its sign and phase have not been measured.
- The stated 50 kHz EOM modulation is not reliably resolved in the I/Q records.
  No measured EOM Hz/V is assigned here. Verify the voltage at the live Sirah
  input and repeat with a clearly detectable modulation line.
- A mixer amplitude near 0.15 V and MON/mixer slope near 3 V/V occurred in prior
  scope records. These do not by themselves calibrate the actual EOM voltage.
- The time-domain illustration assumes K_E = 1 MHz/V, an EOM pole at 1 MHz,
  100 ns delay, a 0.15 V peak mixer, P gain 2 V/V, a 5 kHz PI corner, and a
  ±1 V controller limit. These numbers are **illustrative, not inferred**.
  The piezo illustration uses a hypothetical 8 kHz pole. Its correction is
  plotted in Hz to avoid silently extrapolating the 500 Hz calibration to DC.
- No noise, AM-to-PM conversion, laser mode hopping, mechanical resonances,
  detector offsets, finite amplifier slew, or RF dropouts are simulated.

## 1. A phase winding does not reset a mixer

Define phase as laser minus reference, and positive actuator gain as increasing
laser frequency. With e = Kd sin(phi) and a restoring P controller u = -G e,

    dphi/dt = 2*pi*(detuning - F_P*sin(phi)),  F_P = |K_E*G*Kd| [Hz].

For an ideal instantaneous actuator and no voltage clipping:

- A stable fixed phase exists if |detuning| < F_P.
- The stable phase is asin(detuning/F_P), using the appropriate restoring
  branch. The local response weakens near the edge because cos(phi) decreases.
- Outside this interval the mixer remains smooth and periodic. The mean
  residual frequency is sign(detuning)*sqrt(detuning^2 - F_P^2).
- A phase turn is not a reset or intrinsic discontinuity in this analog
  detector. A wrap can accompany loss of lock, but it is not the mechanism that
  damages an otherwise well-behaved controller.

`ideal_mixer_capture.png` shows the fixed and running cases. Numerical checks
match both the static phase and the running-state winding rate. Consequently,
"correct 1 MHz before the next wrap" is useful intuition about response speed,
but is not a sufficient or universal acquisition criterion.

## 2. P-only pull range and bandwidth are tied together

Around the zero-phase lock point, an ideal frequency actuator gives

    L(s) = 2*pi*F_P / s.

Thus its small-signal unity-gain frequency equals F_P. Raising P enough to
correct a static 1 MHz offset simultaneously asks for order-MHz gain bandwidth.
With an assumed actuator pole f_a and delay tau,

    L(s) = 2*pi*F_P / [s*(1+s/(2*pi*f_a))] * exp(-s*tau),
    PM = 90 deg - atan(f_u/f_a) - 360*f_u*tau.

`proportional_range_delay_tradeoff.png` plots two assumed poles and three
assumed delays. It demonstrates a tradeoff, **not the apparatus phase margin**.
For example, an assumed 1 MHz pole and 150 ns delay allow only about 450 kHz
of ideal P holding range at 45 degrees margin. Actual capture can be narrower.

An integral controller can store the required DC actuator voltage without
raising high-frequency P gain by the same factor. It does not create physical
voltage headroom and does not guarantee acquisition from rapidly slipping
phase. For a measured K_E, the required driver-input voltage is simply

    |V_required| = |detuning| / |K_E|.

## 3. A capacitor alone does not solve offload

The illustrative simulation includes controller voltage clipping, conditional
integrator anti-windup, a delayed one-pole EOM, and an optional coupling filter

    H_HP(s) = s/(s + omega_c).

A constant controller voltage decays out of the EOM path. A controller ramp
still produces a sustained EOM correction. If the piezo never takes over, the
pre-capacitor controller voltage can keep ramping until it reaches its limit.

`slow_offload_illustration.png` starts inside the ideal P capture basin, then
changes the required correction from 20 to 300 kHz over 20 ms. It compares:

1. DC-coupled PI: holds the correction in the EOM controller voltage.
2. 159 Hz coupling without offload: the pre-capacitor controller reaches its
   limit and loses phase lock, despite the modest required physical frequency
   correction.
3. Coupling plus integral offload: the direct piezo supplies the lasting
   correction and the EOM controller remains near its center.
4. A complementary AC/DC split, described below, also maintains correction.

These traces illustrate holding/offload after an initial near-resonance
condition. They do **not** demonstrate acquisition from the measured free-running
noise. Integrator anti-windup in the model may also be better than the real
FALC's behavior; the user's hardware can only reset some integrators by toggling.

## 4. Direct piezo access permits a simpler alternative

If the same FALC controller output u is AC-coupled to the EOM and low-pass
filtered/scaled to a direct piezo input, use

    V_E = H_HP*u,
    V_P = held_coarse_bias + (K_E/K_P)*H_LP*u,
    H_LP(s) = omega_c/(s + omega_c).

For flat actuators and the correct relative polarity,

    K_E*H_HP*u + K_P*(K_E/K_P)*H_LP*u = K_E*u.

The two branches then behave like one frequency actuator through the splitting
region. The existing FALC PI supplies low-frequency phase gain; no second
integrator is intrinsically required in the MON-to-piezo branch. This is a
minimal functional version of slow/fast actuator sharing, not an exact copy
of the paper's circuit. The paper also has a separate much faster EOM path.

It requires an actual direct piezo input, a usable DC-coupled MON signal taken
before the EOM capacitor, the actual EOM/piezo sensitivity ratio, and sufficiently
flat actuator responses near the chosen split frequency. A finite piezo pole,
gain mismatch or opposite sign spoils exact complementarity. The ±5 V direct
piezo range is a bound, not a reason to apply full-scale scans immediately.

Alternatively, an integral offload can drive the average EOM command toward
zero. Without the coupling capacitor, a first estimate is

    dV_P/dt = 2*pi*f_offload*(K_E/K_P)*(u - u_center).

This expression presumes a fast locked inner loop and known actuator gains.
With AC coupling it is no longer a simple one-pole offload: even in the ideal
model its slow characteristic becomes s^2 + omega_o*s + omega_o*omega_c.
Making offload much slower than the coupling corner can therefore cause a
poorly damped exchange between actuators. The complementary split is easier
to audit before adding an independent offload integrator.

## Proposed acquisition experiment after EOM calibration

1. Verify the direct-piezo voltage at the actual input, measure its DC/low-
   frequency gain and sign, and verify the EOM injection tone and Hz/V. A clean
   complex frequency response is desirable; magnitude alone cannot establish
   delay, all-pass phase, resonance phase, or stable loop gain.
2. Use a bounded direct-piezo scan or frequency-error integrator to bring the
   beat near the analog mixer LO. For scale only, the measured 500 Hz piezo
   gain means a 1 MHz change requires about 41–83 mV, and 100 kHz about
   4–8 mV, depending on the generator-load ambiguity and low-frequency gain.
3. Hold the acquired **piezo voltage** while testing the analog phase loop.
   This avoids a second hidden controller continuing to integrate the old
   FPGA error while capture is assessed. Holding requires an appropriate
   direct actuator command; it is not equivalent to muting an external error
   signal sent into the Matisse's internal integrator.
4. Initially use moderate restoring P, then low-frequency PI gain at fixed
   high-frequency P. Confirm bounded phase in the I/Q record and absence of
   fast growth before changing the slow actuator branch. The remaining
   frequency excursion must be within the EOM's measured voltage authority.
5. For a capacitor around 100 nF into a real 10 kOhm input, the split is about
   159 Hz. Try a matched low-pass/scaled-P MON-to-direct-piezo branch while
   holding the coarse bias. Check that it removes lasting EOM demand without
   injecting fast MON fluctuations into the piezo path. Alternatively tune
   integral offload with its interaction with the coupling pole explicitly
   accounted for. Do not enable two independent frequency integrators at full
   gain on the same piezo.
6. Only after stable phase lock persists, reduce the coarse frequency-loop
   authority or retain it as a slow fallback. If a loss begins with fast
   oscillation while actuator voltage is in range, work on fast compensation;
   if it begins with a slow voltage limit, work on sharing/headroom.

An ideal direct frequency-integrator starting scale is
`dV_P/dt = -g * frequency_error_hz`, with `g=2*pi*f_lock/|K_P|`.
At f_lock=100 Hz and K_P=12–24 MHz/V, g is about
2.6e-5–5.2e-5 V/(Hz*s), subject to the unknown DC gain, sign, and dynamics.
This is a physical controller coefficient, **not a specific FPGA register or
knob setting**. Add voltage and slew limits around the already acquired bias.

## Reproduction and validation

Run `python simulate_acquisition.py`. NumPy, SciPy, Matplotlib and Numba are
used; Numba only accelerates the explicit, inspectable state recurrence.
The analytic Adler checks and timestep-halving tests execute every run.
Smooth-case maximum phase changes under a factor-two timestep reduction were
under 8e-5 rad. This validates numerical convergence of those examples, not
the physical correctness of unmeasured amplifier parameters. The oscillatory
post-loss trace is illustrative; its exact waveform is not a prediction.

The JSON records all assumptions and numerical checks; NPZ files contain the
illustrative trajectories with physical column names. The direct piezo ±5 V
range cannot be translated into a measured MHz range by extrapolating one
small-signal 500 Hz calibration across the full actuator stroke.

Reference architecture: Müller et al., https://arxiv.org/pdf/physics/0507187.
