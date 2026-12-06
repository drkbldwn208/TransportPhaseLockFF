"""Illustrative frequency-loop estimates; not a fit to the laser or scope data.

No production HDL, settings, bitstream, or input records are modified.
The step example models only the old detector's frequency term, not its phase
term. The forcing example holds the phase-wrap rate fixed externally, so it
fails when the calculated frequency modulation approaches that wrap rate.
"""
from pathlib import Path
import csv
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy import signal, optimize

OUTPUT = Path(__file__).resolve().parent
frequency_ugf_hz = 8000.0
pole_hz = 8000.0
old_phase_equivalent_span_hz = 245.76e6 / 64
new_half_span_hz = 5e6
gain_ratio = old_phase_equivalent_span_hz / (2 * new_half_span_hz)
new_measurement_delay_s = 1024 / 245.76e6


def step_example(relative_gain, delay_s):
    """Integrator plus one pole; gain chosen for old 8 kHz UGF / 45 deg PM."""
    wc = 2 * np.pi * frequency_ugf_hz
    wp = 2 * np.pi * pole_hz
    gain = wc * np.sqrt(1 + (wc / wp)**2) * relative_gain
    if delay_s:
        # First-order Pade is adequate near this example's ~4 kHz crossover:
        # omega*tau~0.1. It is not an accurate broadband model of the FPGA.
        numerator = np.array([-delay_s / 2, 1]) * gain * wp
        denominator = np.polyadd(np.polymul([1, wp, 0], [delay_s / 2, 1]),
                                 numerator)
    else:
        numerator = [gain * wp]
        denominator = [1, wp, gain * wp]
    time_s = np.linspace(0, .0005, 50001)
    time_s, response = signal.step(signal.TransferFunction(numerator, denominator), T=time_s)
    ugf_rad_s = optimize.brentq(
        lambda w: gain / (w * np.sqrt(1 + (w / wp)**2)) - 1, 10, 1e7)
    phase_margin_deg = 90 - np.degrees(np.arctan(ugf_rad_s / wp)) - np.degrees(ugf_rad_s * delay_s)
    assert np.all(np.real(np.roots(denominator)) < 0)
    assert abs(response[-1] - 1) < 1e-4
    return time_s, 1 - response, dict(
        relative_frequency_gain=relative_gain, added_delay_s=delay_s,
        ugf_hz=ugf_rad_s / (2 * np.pi), phase_margin_deg=phase_margin_deg,
        overshoot_fraction=float(response.max() - 1))


def forced_wrap_rms(detuning_hz):
    """Unclipped sawtooth through a hypothetical single-pole T at 8 kHz.

    A sawtooth with peak-to-peak span B has harmonic peak B/(pi*n).
    Sum the squared harmonic RMS responses. This is an imposed forcing
    calculation, not a self-consistent nonlinear lock acquisition simulation.
    """
    harmonic = np.arange(1, 10001, dtype=float)
    amplitude_peak_hz = old_phase_equivalent_span_hz / (np.pi * harmonic)
    response = 1 / np.sqrt(1 + (harmonic * detuning_hz / frequency_ugf_hz)**2)
    return float(np.sqrt(np.sum((amplitude_peak_hz * response)**2) / 2))


def main():
    plt.rcParams.update({"font.size": 10, "axes.grid": True, "grid.alpha": .25})
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.7), layout="constrained")
    estimates = []
    for gain, delay, label in (
        (1, 0, "Frequency term only: assumed 8 kHz UGF, 45° PM"),
        (gain_ratio, new_measurement_delay_s, "0.384× slope + 4.17 µs extra delay"),
    ):
        t, residual, result = step_example(gain, delay)
        axes[0].plot(t * 1e6, residual, label=label)
        estimates.append(result)
    axes[0].axhline(0, color="k", lw=.7)
    axes[0].set(xlabel="Time after a frequency step [µs]", ylabel="Residual frequency / initial frequency step",
                title="Gain-reduction example — not a complete old/new loop model", xlim=(0, 250))
    axes[0].legend(fontsize=8)
    detunings = np.geomspace(1e4, 3e6, 200)
    rms = np.array([forced_wrap_rms(d) for d in detunings])
    axes[1].loglog(detunings / 1e3, rms / 1e3, label="Imposed wrapped-phase forcing estimate")
    axes[1].loglog(detunings / 1e3, detunings / 1e3, ":", color="k", label="Ripple RMS = assumed detuning")
    axes[1].fill_between(detunings / 1e3, 1e-2, 2e4, where=rms >= .3 * detunings,
                         color="#d18d24", alpha=.14, label="Large perturbation: approximation unreliable")
    rows = []
    for d in (1e6, 300e3, 100e3):
        r = forced_wrap_rms(d)
        rows.append(dict(detuning_hz=d, forced_ripple_rms_hz=r, rms_over_detuning=r/d))
        axes[1].plot(d / 1e3, r / 1e3, "o", color="#1f77b4")
        axes[1].annotate(f"{r/1e3:.1f} kHz", (d/1e3, r/1e3), xytext=(6, 5), textcoords="offset points", fontsize=9)
    axes[1].set(xlabel="Externally imposed phase-wrap rate / detuning [kHz]",
                ylabel="Calculated frequency ripple RMS [kHz]", ylim=(1, 1500),
                title="Separate model: ideal 8 kHz single-pole closed-loop response")
    axes[1].legend(fontsize=8)
    fig.suptitle("Conditional calculations: 8 kHz is assumed to be the full frequency-loop UGF\n"
                 "Scope records do not identify actual frequency overshoot; these curves are not measured", fontsize=11)
    fig.savefig(OUTPUT / "conditional_piezo_estimates.png", dpi=180)
    plt.close(fig)
    summary = dict(
        scope_frequency_reconstruction_possible=False,
        new_to_old_frequency_slope=gain_ratio,
        new_averaging_delay_phase_deg_at_8khz=360 * frequency_ugf_hz * new_measurement_delay_s,
        old_phase_term_equivalent_peak_hz=old_phase_equivalent_span_hz / 2,
        old_phase_term_equivalent_rms_hz=old_phase_equivalent_span_hz / np.sqrt(12),
        phase_to_frequency_detector_characteristic_hz=old_phase_equivalent_span_hz / (2*np.pi),
        step_examples=estimates, imposed_forcing_examples=rows)
    (OUTPUT / "estimates.json").write_text(json.dumps(summary, indent=2) + "\n")
    with (OUTPUT / "imposed_forcing_examples.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
