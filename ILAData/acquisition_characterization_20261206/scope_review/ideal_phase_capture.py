"""Illustrate sinusoidal mixer capture, not fit the experimental laser.

The ideal frequency actuator has constant gain, zero delay, unlimited slew,
and proportional feedback. F_hz is its maximum sinusoidal frequency correction.
This model separates correction authority from the phase wrapping symptom.
"""
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.integrate import solve_ivp

output = Path(__file__).resolve().parent
detuning_hz = 1e6
time_s = np.linspace(0, 10e-6, 5001)
plt.rcParams.update({"font.size": 10, "axes.grid": True, "grid.alpha": .25})
fig, axes = plt.subplots(1, 3, figsize=(14, 4.6), layout="constrained")

for authority_hz in (0.6e6, 1.01e6, 1.5e6):
    def phase_rate(t, phase):
        return 2*np.pi*(detuning_hz-authority_hz*np.sin(phase))
    solution = solve_ivp(phase_rate, (time_s[0], time_s[-1]), [0.0],
                         t_eval=time_s, rtol=1e-9, atol=1e-10, max_step=5e-9)
    phase_rad = solution.y[0]
    residual_hz = detuning_hz-authority_hz*np.sin(phase_rad)
    label = f"F = {authority_hz/1e6:g} MHz"
    axes[0].plot(time_s*1e6, phase_rad/(2*np.pi), label=label)
    axes[1].plot(time_s*1e6, residual_hz/1e6, label=label)
    if authority_hz > detuning_hz:
        expected_phase = np.arcsin(detuning_hz/authority_hz)
        assert abs(phase_rad[-1]-expected_phase) < 2e-4

axes[0].set(xlabel="Time (µs)", ylabel="Unwrapped phase (turns)",
            title="1 MHz initial detuning; ideal P feedback")
axes[0].legend(fontsize=9)
axes[1].set(xlabel="Time (µs)", ylabel="Residual detuning (MHz)",
            title="Near the authority limit, restoring gain falls")

tau_s = np.geomspace(20e-9, 1e-6, 300)
# Phase plant 1/s plus pure delay; 45 degree phase margin requires 2*pi*fc*tau=pi/4.
axes[2].loglog(tau_s*1e9, 1/(8*tau_s)/1e6)
axes[2].axhline(1, color="grey", ls="--", lw=1)
axes[2].set(xlabel="Assumed total loop delay (ns)", ylabel="Crossover for 45° margin (MHz)",
            title="P + ideal frequency actuator + pure delay")
fig.suptitle("Illustrations only: F = |Kν| × proportional gain × mixer peak voltage\n"
             "No measured actuator poles, controller integrators, noise, or voltage slew included", fontsize=12)
fig.savefig(output/"ideal_phase_capture.png", dpi=180)
plt.close(fig)
