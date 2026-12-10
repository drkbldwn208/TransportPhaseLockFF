"""Illustrate laser mixer capture and slow actuator offload; not a fitted model.

Run: python simulate_acquisition.py

The present records do not establish EOM Hz/V or the full loop phase response.
Accordingly, this script validates the ideal proportional capture law, plots
conditional gain/delay limits, and demonstrates slow offload using explicitly
assumed actuator parameters. It must not be used to select unverified gains.
No FPGA, instrument, or input-data file is modified.
"""

from pathlib import Path
import json

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.integrate import solve_ivp
from scipy.optimize import brentq
from numba import njit


OUTPUT = Path(__file__).resolve().parent
TWO_PI = 2.0 * np.pi


def simulate_ideal_proportional(detuning_ratio, duration_cycles=12.0):
    """Adler equation in units tau=t*F_P, with F_P=|K_E G K_d| in Hz.

    phi = phase of laser minus reference; positive phi produces a negative
    actuator correction. No poles, delay, noise, or voltage clipping here.
    """
    time_cycles = np.linspace(0, duration_cycles, 12001)
    solution = solve_ivp(
        lambda tau, phi: TWO_PI * (detuning_ratio - np.sin(phi)),
        [0, duration_cycles], [0.0], t_eval=time_cycles,
        rtol=1e-10, atol=1e-12, max_step=0.01,
    )
    return time_cycles, solution.y[0]


def ideal_validation_and_plot():
    fig, axes = plt.subplots(2, 1, figsize=(9, 7), sharex=True)
    checks = []
    for ratio in (0.5, 0.95, 1.2):
        time_cycles, phase_rad = simulate_ideal_proportional(ratio)
        label = rf"$\Delta\nu/F_P={ratio:g}$"
        axes[0].plot(time_cycles, phase_rad / TWO_PI, label=label)
        axes[1].plot(time_cycles, np.sin(phase_rad), label=label)
        if ratio < 1:
            expected_rad = float(np.arcsin(ratio))
            error_rad = float(phase_rad[-1] - expected_rad)
            assert abs(error_rad) < 1e-7
            checks.append({"detuning_over_proportional_range": ratio,
                           "expected_equilibrium_rad": expected_rad,
                           "numerical_error_rad": error_rad})
        else:
            # A full winding time avoids transient/end-point bias in average FM.
            crossing_times = np.interp(
                TWO_PI * np.arange(1, int(phase_rad[-1] / TWO_PI) + 1),
                phase_rad, time_cycles)
            measured_ratio = float(1 / np.mean(np.diff(crossing_times)))
            expected_ratio = float(np.sqrt(ratio * ratio - 1))
            assert abs(measured_ratio / expected_ratio - 1) < 1e-5
            checks.append({"detuning_over_proportional_range": ratio,
                           "expected_mean_residual_over_range": expected_ratio,
                           "numerical_mean_residual_over_range": measured_ratio})
    axes[0].set_ylabel("Unwrapped phase [turns]")
    axes[1].set_ylabel("Mixer error / peak voltage")
    axes[1].set_xlabel(r"Time $t F_P$ [dimensionless]; 1 unit = 10 µs if $F_P$ = 100 kHz")
    axes[0].legend(loc="upper left")
    axes[0].set_title("Ideal proportional phase lock: a winding does not reset the mixer")
    for ax in axes:
        ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(OUTPUT / "ideal_mixer_capture.png", dpi=180)
    plt.close(fig)
    return checks


def crossover_hz(proportional_range_hz, actuator_pole_hz):
    """Solve |L|=1 for L=2pi*F_P / [s*(1+s/(2pi*f_a))]."""
    ratio = proportional_range_hz / actuator_pole_hz
    # Algebraically stable form of f^2 = f_a^2*(sqrt(1+4ratio^2)-1)/2.
    return proportional_range_hz * np.sqrt(2 / (1 + np.sqrt(1 + 4 * ratio**2)))


def delay_sensitivity_plot():
    ranges_hz = np.geomspace(1e4, 1e7, 500)
    delays_s = (50e-9, 150e-9, 300e-9)
    poles_hz = (3e5, 1e6)
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8), sharey=True)
    results = []
    for ax, pole_hz in zip(axes, poles_hz):
        crossover = crossover_hz(ranges_hz, pole_hz)
        for delay_s in delays_s:
            margins = 90 - np.degrees(np.arctan(crossover / pole_hz)) - 360 * crossover * delay_s
            ax.semilogx(ranges_hz / 1e6, margins, label=f"Delay {delay_s*1e9:.0f} ns")
            def margin_at(freq_range):
                fc = crossover_hz(freq_range, pole_hz)
                return 90 - np.degrees(np.arctan(fc / pole_hz)) - 360 * fc * delay_s
            limit = brentq(lambda value: margin_at(value) - 45, 1, 1e8)
            results.append({"assumed_actuator_pole_hz": pole_hz,
                            "assumed_delay_s": delay_s,
                            "proportional_capture_range_at_45deg_hz": limit,
                            "crossover_at_45deg_hz": float(crossover_hz(limit, pole_hz))})
        ax.axhline(45, color="0.4", ls="--", label="45° reference")
        ax.axhline(0, color="0.2", lw=1)
        ax.axvline(1, color="0.65", ls=":")
        ax.set_ylim(-100, 95)
        ax.set_title(f"Assumed actuator pole: {pole_hz/1e6:g} MHz")
        ax.set_xlabel(r"Ideal P-only holding range $F_P=|K_E G K_d|$ [MHz]")
        ax.grid(alpha=0.3)
    axes[0].set_ylabel("Small-signal phase margin [degrees]")
    axes[0].legend(fontsize=9)
    fig.suptitle("Sensitivity study only: neither pole nor total delay is measured here")
    fig.tight_layout()
    fig.savefig(OUTPUT / "proportional_range_delay_tradeoff.png", dpi=180)
    plt.close(fig)
    return results


@njit
def integrate_two_actuators(duration_s, dt_s, save_stride, detuning_start_hz,
                            detuning_end_hz, initial_phase_rad,
                            mixer_peak_V, proportional_gain, integral_corner_hz,
                            eom_hz_per_V, command_limit_V, eom_pole_hz, delay_s,
                            coupling_corner_hz, offload_corner_hz,
                            piezo_pole_hz, piezo_frequency_limit_hz,
                            complementary_split=False):
    """Explicit causal recurrence with exact exponential actuator/RC updates.

    Controller: u = clip[-G Kd sin(phi) + z]; zdot = -2pi fi G Kd sin(phi).
    Conditional integration stops z from pushing farther into a voltage rail.
    Coupler: xdot=2pi fHP*(u-x), so the EOM drive is u-x (or u if bypassed).
    EOM: one-pole response to delayed drive, converted from volts to Hz.
    Direct piezo offload: commanded_frequency_dot = 2pi fo K_E * u.
    Alternative complementary split: commanded_piezo_frequency = K_E * x,
    where x is the same low-pass response removed from the EOM command.
    Positive K_E is a sign convention; electronic polarity must supply the
    negative sign in the phase controller. Offload sees the PRE-capacitor u.
    Piezo is expressed in Hz, since its low-frequency volts-to-Hz conversion
    has not been measured. Its one-pole response is also only an assumption.
    """
    n_steps = int(round(duration_s / dt_s))
    delay_steps = max(0, int(round(delay_s / dt_s)))
    buffer = np.zeros(delay_steps + 1)
    rows = n_steps // save_stride + 1
    result = np.zeros((rows, 8))
    phi = initial_phase_rad
    integral_V = 0.0
    blocked_dc_V = 0.0
    eom_V = 0.0
    piezo_target_hz = 0.0
    piezo_hz = 0.0
    eom_alpha = -np.expm1(-TWO_PI * eom_pole_hz * dt_s)
    piezo_alpha = -np.expm1(-TWO_PI * piezo_pole_hz * dt_s)
    coupling_alpha = -np.expm1(-TWO_PI * coupling_corner_hz * dt_s)
    row = 0
    for n in range(n_steps + 1):
        t = n * dt_s
        detuning_hz = detuning_start_hz + (detuning_end_hz - detuning_start_hz) * t / duration_s
        error_V = mixer_peak_V * np.sin(phi)
        requested_V = -proportional_gain * error_V + integral_V
        command_V = max(-command_limit_V, min(command_limit_V, requested_V))
        residual_hz = detuning_hz + eom_hz_per_V * eom_V + piezo_hz
        if n % save_stride == 0:
            result[row, 0] = t
            result[row, 1] = phi
            result[row, 2] = error_V
            result[row, 3] = command_V
            result[row, 4] = eom_V
            result[row, 5] = piezo_hz
            result[row, 6] = residual_hz
            result[row, 7] = detuning_hz
            row += 1
        integral_rate_V_per_s = -TWO_PI * integral_corner_hz * proportional_gain * error_V
        pushes_high = requested_V >= command_limit_V and integral_rate_V_per_s > 0
        pushes_low = requested_V <= -command_limit_V and integral_rate_V_per_s < 0
        if not (pushes_high or pushes_low):
            integral_V += integral_rate_V_per_s * dt_s
        if coupling_corner_hz > 0:
            coupled_drive_V = command_V - blocked_dc_V
            blocked_dc_V += coupling_alpha * (command_V - blocked_dc_V)
        else:
            coupled_drive_V = command_V
        write_index = n % len(buffer)
        buffer[write_index] = coupled_drive_V
        delayed_drive_V = buffer[(n + 1) % len(buffer)]
        eom_V += eom_alpha * (delayed_drive_V - eom_V)
        if complementary_split:
            piezo_target_hz = eom_hz_per_V * blocked_dc_V
        else:
            piezo_target_hz += TWO_PI * offload_corner_hz * eom_hz_per_V * command_V * dt_s
        piezo_target_hz = max(-piezo_frequency_limit_hz, min(piezo_frequency_limit_hz, piezo_target_hz))
        piezo_hz += piezo_alpha * (piezo_target_hz - piezo_hz)
        # Forward phase update uses frequency at start of step: causal, first order.
        phi += TWO_PI * residual_hz * dt_s
    return result


def offload_illustration():
    # ALL numerical EOM, controller and dynamic values below are assumptions.
    # This test begins inside the proportional basin and introduces slow drift;
    # it illustrates HOLDING/offload, not guaranteed acquisition from 1 MHz away.
    assumptions = dict(
        duration_s=0.020, dt_s=20e-9, save_stride=100,
        detuning_start_hz=20e3, detuning_end_hz=300e3,
        initial_phase_rad=0.0, mixer_peak_V=0.15,
        proportional_gain=2.0, integral_corner_hz=5e3,
        eom_hz_per_V=1e6, command_limit_V=1.0,
        eom_pole_hz=1e6, delay_s=100e-9,
        piezo_pole_hz=8e3, piezo_frequency_limit_hz=2e6,
    )
    cases = [
        ("DC-coupled PI; no offload", 0.0, 0.0, False),
        ("159 Hz coupling; no offload", 159.0, 0.0, False),
        ("159 Hz coupling; 100 Hz integral offload", 159.0, 100.0, False),
        ("159 Hz complementary AC/DC split", 159.0, 0.0, True),
    ]
    fig, axes = plt.subplots(3, 1, figsize=(10, 9), sharex=True)
    summaries = []
    for label, coupling_hz, offload_hz, complementary in cases:
        parameters = dict(assumptions, coupling_corner_hz=coupling_hz,
                          offload_corner_hz=offload_hz,
                          complementary_split=complementary)
        result = integrate_two_actuators(**parameters)
        axes[0].plot(result[:, 0] * 1e3, result[:, 3], label=label)
        axes[1].plot(result[:, 0] * 1e3, result[:, 4] * assumptions["eom_hz_per_V"] / 1e3)
        axes[2].plot(result[:, 0] * 1e3, result[:, 5] / 1e3)
        key = label.replace(";", "").replace(" ", "_").replace("/", "_")
        np.savez_compressed(OUTPUT / f"illustration_{key}.npz", trace=result,
                            columns=np.array(["time_s", "phase_rad", "mixer_V", "controller_V",
                                              "eom_drive_V", "piezo_correction_hz",
                                              "residual_frequency_hz", "free_detuning_hz"]))
        summaries.append({"case": label,
                          "final_controller_command_V": float(result[-1, 3]),
                          "final_eom_correction_hz": float(result[-1, 4] * assumptions["eom_hz_per_V"]),
                          "final_piezo_correction_hz": float(result[-1, 5]),
                          "final_residual_hz": float(result[-1, 6]),
                          "net_unwrapped_turns": float((result[-1, 1] - result[0, 1]) / TWO_PI)})
    axes[0].set_ylabel("Controller before capacitor [V]")
    axes[1].set_ylabel("EOM frequency correction [kHz]")
    axes[2].set_ylabel("Piezo frequency correction [kHz]")
    axes[2].set_xlabel("Time [ms]")
    axes[0].legend(fontsize=9)
    axes[0].set_title("Illustration only: a capacitor alone can make the controller ramp into its rail")
    for ax in axes:
        ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(OUTPUT / "slow_offload_illustration.png", dpi=180)
    plt.close(fig)

    # Timestep check on the no-offload DC case, which remains locked and smooth.
    params = dict(assumptions, duration_s=0.002,
                  coupling_corner_hz=0.0, offload_corner_hz=0.0)
    coarse = integrate_two_actuators(**params)
    params["dt_s"] /= 2
    params["save_stride"] *= 2
    fine = integrate_two_actuators(**params)
    phase_difference_rad = float(np.max(np.abs(coarse[:, 1] - fine[:, 1])))
    assert phase_difference_rad < 0.03
    # Separate smooth coupled/offload case validates both slow state equations.
    params = dict(assumptions, duration_s=0.002,
                  coupling_corner_hz=159.0, offload_corner_hz=100.0)
    coarse = integrate_two_actuators(**params)
    params["dt_s"] /= 2
    params["save_stride"] *= 2
    fine = integrate_two_actuators(**params)
    coupled_difference_rad = float(np.max(np.abs(coarse[:, 1] - fine[:, 1])))
    assert coupled_difference_rad < 0.03
    frequencies_hz = np.geomspace(0.01, 1e7, 1000)
    s = 1j * TWO_PI * frequencies_hz
    wc = TWO_PI * 159
    complementary_error = float(np.max(np.abs(s / (s + wc) + wc / (s + wc) - 1)))
    assert complementary_error < 1e-14
    return {"assumptions_NOT_measurements": assumptions,
            "cases": summaries,
            "time_step_convergence_max_phase_error_rad": phase_difference_rad,
            "coupled_time_step_convergence_max_phase_error_rad": coupled_difference_rad,
            "ideal_complementary_split_frequency_response_error": complementary_error}


def main():
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    summary = {
        "purpose": "Illustrative nonlinear capture and offload, NOT a fitted prediction of this apparatus",
        "known_limit": "The EOM calibration tone is not yet reliably detected; EOM Hz/V remains unknown",
        "ideal_adler_validation": ideal_validation_and_plot(),
        "conditional_delay_tradeoff": delay_sensitivity_plot(),
        "slow_offload_example": offload_illustration(),
    }
    (OUTPUT / "simulation_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
