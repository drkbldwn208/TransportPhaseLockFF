# Transversely pumped Dy cavity, ramp and sudden release

This calculation compares the light emitted by an organizing condensate and its momentum distribution after release at fixed pump power. The pump power rises linearly over 5 ms, reaches 1.10 times the clean static threshold, holds for 1 ms, then switches off suddenly. Threshold is crossed 0.455 ms before the start of the hold. Time-of-flight populations are the squared momentum amplitudes at release, assuming ballistic expansion and resolved peaks.

## Physical model and conventions

The cloud is a noninteracting, initially zero-momentum condensate of 50,000 Dy-162 atoms in crossed, perpendicular standing waves at 741 nm. All atoms couple to the transverse mode envelope with peak coupling. The cavity and pump axes are x and z. The input values in cycles/s are g0 = 24 kHz, atomic detuning −20 MHz and cavity detuning −10 MHz from the atom-shifted normal phase. The 440 kHz intensity FWHM gives a field HWHM of 220 kHz. The calculated clean threshold is 5.643 recoil energies of pump lattice depth, giving 6.207 at full power. There is no independent background lattice. Contact and dipolar interactions, a thermal component, finite cloud size, multilevel structure and mechanical lattice shaking are omitted.

Put D = pump minus atom frequency, C = cos(kx), Z = cos(kz), Θ = ⟨CZ⟩, B = ⟨C²⟩, and a = intracavity field in square-root photons. In Hz the atomic Hamiltonian is

    H/h = kinetic/h + Ω²/D Z² + g0²/D |a|² C² + 2 Ω g0/D Re(a) CZ.

The classical cavity equation is

    da/dt = 2π [(i Δeff − κ) a − i N (Ω g0/D) Θ],
    Δeff = Δbare + δν(t) − N (g0²/D) B.

Here D = −20 MHz + δν(t). Δbare is chosen so that Δeff = −10 MHz in the normal state at zero frequency error. Ω² is proportional to programmed power. The susceptibility of the normal state is computed in the pump Bloch bands to find threshold. Propagation uses both dimensions of the atomic orbital with even cosine modes to 6 ħk on each axis and the dynamically driven cavity field. Momentum cutoff 8 and double sampling rate were checked on matched clean, replay and tone runs. Comparison of the steady state with an independent self-consistent ground-state solver gave 1.216 photons and 8.016% in the four diagonal peaks at final power. The ramp need not end in that state.

The same small complex initial checkerboard excitation, drawn with half an atom of mean population, is used for each matched group of shots. Its phase and magnitude vary between groups. This lets a classically symmetric cloud choose a checkerboard. The optional vacuum-force run also applies a shared stochastic interference force calibrated to the low-frequency quadrature noise of the detuned cavity. It approximates the dominant radiation-force diffusion. It does not simulate individual photodetection events or a fully quantum gas.

## Inputs and outputs

The default study uses 16 disjoint 6 ms segments from each of the two December 9 FLI 6 / FLD 7 locked-reference records named in noise_input.py. Each full capture is independently centered, low-passed at 1 MHz, then resampled to 3.84 MS/s. The frequency waveform moves both atomic and cavity detunings together. The conversion treats the measured relative beat as absolute pump frequency with positive optical sign. The coherent 100 kHz tone has the same RMS (147.47 kHz) and a random start phase for each seed. The optional larger 100 kHz tone has 2 MHz peak deviation.

Run from this directory with NumPy, SciPy, Matplotlib and Numba installed.

    python cavity_ramp.py
    python plot_ramp.py
    python cavity_ramp.py --vacuum
    python plot_ramp.py vacuum_results.npz
    python large_tone.py

The three-case archives contain obs[case, shot, time, observable] in the order clean, measured, matched tone. Observables are coherent intracavity photons, signed Θ, combined four (±1,±1) populations, combined pump-axis (0,±2) populations, release kinetic energy in recoil units, central peak population, B, and ⟨Z²⟩. Times are seconds. The cosine basis already combines the symmetry-related peaks. full_photon contains coherent photon number at the full sample rate. The 30 kHz–1 MHz photon fluctuation is the RMS bandpass signal divided by that shot’s mean photon number over the same window. The release-energy observable includes diffraction energy and cannot be directly interpreted as temperature.

[Crossed standing-wave cavity experiment](https://arxiv.org/abs/0912.3261) · [Mean-field self-organization and threshold](https://arxiv.org/abs/0801.4771) · [Spontaneous lattice recoil](https://arxiv.org/abs/1002.5018).

## Detuning and power sensitivity

The script scan_settings.py recomputes threshold at each central detuning and reuses the 32 seeds and disjoint noise segments. The per-shot CSVs give released checkerboard populations, hold-averaged ordered populations, and photon statistics. The primary replay bandwidth is 1 MHz. The native-sample-rate check (bandwidth_check.py --bragg) compares 1 and 3 MHz input cutoffs for eight matched shots at the original detunings and 1.05, 1.06, and 1.20 threshold power. Treat near-resonant absolute populations with extra care. At −1 MHz shifted cavity detuning some individual release predictions have large timestep sensitivity, although a strong optical response persists. At −2 MHz the mean ordering and mean light are more robust than a specific release population.

    python scan_settings.py
    python scan_settings.py --vacuum
    python scan_settings.py --power 1.04 1.05 1.06 1.07 1.08 1.10 1.12 1.14 1.16 1.18 1.20 1.22 1.25 1.30
    python plot_power_scan.py
    python bandwidth_check.py --bragg
