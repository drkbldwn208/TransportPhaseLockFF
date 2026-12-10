"""Simulate two resonances, both real ADCs and the complete optical sweep analysis."""
from pathlib import Path
import sys

import matplotlib.pyplot as plt
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from eom_demod import analyze_block
from eom_fit import fit_modes


def run():
    rng = np.random.default_rng(208)
    clk_hz = 125e6
    if_hz = 2e6
    input_peak_codes = 302
    v_per_count = 1 / 8192
    pole_hz = np.array([207_880., 209_730.])
    zero_hz = np.array([208_480., 210_180.])
    pole_width_hz = np.array([490., 720.])
    zero_width_hz = np.array([650., 840.])
    f = np.round(np.arange(204_000., 214_001., 125.) * 2**32 / clk_hz) * clk_hz / 2**32
    # Each point is already settled. Center frequencies and f0/Q are fictional.
    truth = np.full(f.shape, 1.5e6*np.exp(-0.35j), dtype=complex)
    for fp, wp, fz, wz in zip(pole_hz, pole_width_hz, zero_hz, zero_width_hz):
        truth *= ((fz-f)*(fz+f) + 1j*wz*f) / ((fp-f)*(fp+f) + 1j*wp*f)
    # CIC3 decimation by 8 equals three length-8 boxcars. Integer division
    # reproduces the RTL truncation. Both ADC channels have identical latency.
    box = np.ones(8, dtype=np.int32)
    taps = np.convolve(np.convolve(box, box), box)
    def adc(volts):
        codes = np.clip(np.rint(volts/v_per_count), -8192, 8191).astype(np.int32)
        return (np.convolve(codes, taps, mode="valid")[::8] // 512) * v_per_count

    t = np.arange(175_103) / clk_hz  # arbitrary-length 1.40 ms captures
    h = np.empty_like(truth)
    for k, (frequency, gain) in enumerate(zip(f, truth)):
        theta = rng.uniform(-np.pi, np.pi)
        phase = 2*np.pi*frequency*t + theta
        # 12-bit phase LUT address, 14-bit signed DAC code. The steady-state
        # actuator model below uses the fundamental of this quantized sine.
        address = np.floor(phase / (2*np.pi) * 4096)
        drive_v = np.rint(input_peak_codes*np.cos(2*np.pi*address/4096)) * v_per_count
        drive_phase = phase - np.pi/4096
        # Integrated optical FM plus 130 kHz of slow, unrelated laser FM.
        pm = (input_peak_codes*v_per_count/frequency *
              np.sin(drive_phase + np.angle(gain)) * abs(gain))
        wander = 130_000/3217 * np.sin(2*np.pi*3217*t + rng.uniform(-np.pi, np.pi))
        carrier = 2*np.pi*(if_hz + rng.uniform(-80e3, 80e3))*t + rng.uniform(-np.pi, np.pi)
        envelope = .15*(1 + .12*np.sin(2*np.pi*1381*t))
        mixer_v = .018 + envelope*np.cos(carrier + wander + pm)
        drive = adc(drive_v + rng.normal(0, .0006, len(t)))
        mixer = adc(mixer_v + rng.normal(0, .0015, len(t)))
        result = analyze_block(drive, mixer, clk_hz/8, frequency, if_hz)
        assert result["valid"], (frequency, result["flags"])
        h[k] = result["h_freq_hz_per_v"]
    fit = fit_modes(f, h, [207_700., 209_900.], [208_650., 210_000.], width_hz=620)
    assert not fit["touches_fit_bound"]
    model = fit["predicted_hz_per_v"]
    parameters = np.array([[m["pole_hz"], m["pole_width_hz"], m["zero_hz"], m["signed_zero_width_hz"]]
                           for m in fit["modes"]])
    errors = parameters - np.column_stack((pole_hz, pole_width_hz, zero_hz, zero_width_hz))
    gain_err_pct = 100*np.max(abs(abs(h/truth)-1))
    phase_err_deg = np.max(abs(np.angle(h/truth, deg=True)))
    print(f"{len(f)} valid frequency points. Worst gain error {gain_err_pct:.3f}%, phase error {phase_err_deg:.3f} deg.")
    print("Fitted minus injected [pole center, pole width, zero center, zero width] (Hz):")
    print(np.round(errors, 2))
    assert gain_err_pct < 1.0 and phase_err_deg < 0.7 and np.max(abs(errors)) < 10.
    dest = root/"validation"
    dest.mkdir(exist_ok=True)
    fig, axes = plt.subplots(2, 1, sharex=True, figsize=(7.3, 4.9), layout="constrained")
    for axis, transform, units in zip(axes, (lambda z: abs(z)/1e6, lambda z: np.angle(z, deg=True)),
                                      ("FM gain (MHz/V)", "FM phase (deg)")):
        axis.plot(f/1e3, transform(truth), color="#276987", lw=2, label="Injected optical response")
        axis.plot(f/1e3, transform(h), ".", ms=3.5, color="#b9562e", label="Recovered from ADCs")
        axis.plot(f/1e3, transform(model), "--", color="#273d37", lw=.85, label="Pole/zero fit")
        axis.set_ylabel(units)
        axis.grid(alpha=.2)
    axes[0].set_title("Simulated EOM sweep with two resonances and laser frequency wander")
    axes[0].legend(frameon=False, fontsize=8)
    axes[1].set_xlabel("Drive frequency (kHz)")
    fig.savefig(dest/"simulated_sweep.png", dpi=155)


if __name__ == "__main__":
    run()
