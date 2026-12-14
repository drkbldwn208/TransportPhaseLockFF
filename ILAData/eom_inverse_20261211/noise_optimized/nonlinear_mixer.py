"""Replay measured phase fluctuations around an acquired lock with a sine mixer.

The small-signal return L includes the mixer slope at quadrature. With phase
in radians, the normalized feedback law is e = d - L sin(e). The equation is
solved in periodic windows, keeping the measured feedback band, as
e = S d + T [e - sin(e)], where S=1/(1+L) and T=1-S. This harmonic-balance
calculation predicts conditional fluctuations. The slow operating phase,
acquisition dynamics, optical power fades and actuator limits are excluded.
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import signal


OUT = Path(__file__).resolve().parent
DOWNSAMPLED_RECORD = "FreqLockOnly_ch0_D5_20261206_234633_861003.npz"
WINDOW = 65536
WINDOW_COUNT = 16


def measured_windows(path):
    with np.load(path) as record:
        iq = record["i_adc_counts"].astype(np.complex64)
        iq.imag = record["q_adc_counts"]
        sample_rate_hz = float(record["sample_rate_hz"])
    # Same receiver bandwidth as the spectrum used for the optimization.
    mean_rotation = np.angle(np.mean(iq[1:] * iq[:-1].conj(), dtype=np.complex128))
    lowpass = signal.butter(4, 3e6, fs=sample_rate_hz, output="sos")
    starts = np.linspace(WINDOW, len(iq)-2*WINDOW, WINDOW_COUNT, dtype=int)
    # Pad the digital I/Q low-pass. Exclude window FFT boundaries from all results.
    pad = 256
    for start in starts:
        z = iq[start-pad:start+WINDOW+1+pad]
        z = signal.sosfiltfilt(lowpass, z*np.exp(-1j*mean_rotation*np.arange(len(z))))
        increments_rad = np.angle(z[pad+1:-pad] * z[pad:-pad-1].conj())
        yield sample_rate_hz, start, increments_rad


def normalized_disturbance(increments_rad, f_hz, fs_hz, lower_hz, upper_hz):
    # Invert phi[n+1] - phi[n] in the selected band. Unlike an FFT of
    # unwrapped phase, this suppresses spectral leakage from endpoint drift.
    select = (f_hz >= lower_hz) & (f_hz < upper_hz)
    spectrum = np.zeros_like(f_hz, dtype=complex)
    spectrum[select] = np.fft.rfft(increments_rad)[select] / np.expm1(2j*np.pi*f_hz[select]/fs_hz)
    return spectrum


def sine_solution(linear_rad, complementary, start_rad):
    phase_rad = start_rad.copy()
    # The relaxation is only the numerical iteration parameter.
    for iteration in range(160):
        correction = np.fft.irfft(complementary * np.fft.rfft(phase_rad-np.sin(phase_rad)))
        residual_rad = linear_rad + correction - phase_rad
        max_error_rad = np.max(abs(residual_rad))
        if max_error_rad < 1e-7:
            break
        phase_rad += 0.65 * residual_rad
    return phase_rad, max_error_rad


def summarize_record(loop_file, record_path, lower_hz):
    table = pd.read_csv(loop_file)
    hz = table.frequency_hz.to_numpy()
    loop = table.loop_real.to_numpy() + 1j*table.loop_imag.to_numpy()
    assert np.all(np.diff(hz)>0) and hz.min()<=lower_hz and hz.max()>=580000
    band_label = f"{lower_hz/1000:g}_300_rad"
    rows = []
    for fs_hz, start, delta_rad in measured_windows(record_path):
        f_hz = np.fft.rfftfreq(WINDOW, 1/fs_hz)
        passband = (f_hz >= lower_hz) & (f_hz <= 580e3)
        feedback = np.zeros(f_hz.size, dtype=complex)
        feedback[passband] = np.interp(f_hz[passband], hz, loop)
        scoring_band = (f_hz >= lower_hz) & (f_hz < 300e3)
        use = slice(WINDOW//8,-WINDOW//8)
        for upper_hz, scale, taper in [(300e3,.5,False),(300e3,1.,False),(300e3,1.5,False),
                                       (580e3,1.,False),(300e3,1.,True)]:
            weight = np.ones_like(f_hz)
            if taper:
                # Sensitivity test for the sharp edges of the modeled feedback band.
                t = np.minimum((f_hz-lower_hz)/5e3, (580e3-f_hz)/30e3)
                weight = (1-np.cos(np.pi*np.clip(t, 0, 1))) / 2
            sensitivity = 1 / (1 + feedback*weight)
            complementary = 1-sensitivity
            d = scale * normalized_disturbance(delta_rad, f_hz, fs_hz, lower_hz, upper_hz)
            linear_full = np.fft.irfft(sensitivity*d)
            phase, error = sine_solution(linear_full, complementary, linear_full)
            # Independent starting guess checks convergence to the centered solution.
            check, second_error = sine_solution(linear_full, complementary, np.zeros(WINDOW))
            initial_difference = np.max(abs(phase-check))
            converged = max(error, second_error, initial_difference) < 2e-6
            def band_rms(phase_rad, select=scoring_band):
                projected = np.fft.irfft(select*np.fft.rfft(phase_rad))
                return np.sqrt(np.mean(projected[use]**2))
            rows.append(dict(start_s=start/fs_hz, upper_input_kHz=upper_hz/1000, scale=scale, edge_taper=taper,
                             **{f"source_rms_{band_label}": band_rms(np.fft.irfft(d)),
                                f"linear_rms_{band_label}": band_rms(linear_full),
                                f"sine_rms_{band_label}": band_rms(phase) if converged else np.nan},
                             mean_local_slope_ratio=np.mean(np.cos(phase[use])) if converged else np.nan,
                             fraction_above_pi_over_2=np.mean(abs(phase[use])>np.pi/2) if converged else np.nan,
                             converged=converged, max_equation_error_rad=max(error,second_error),
                             max_initial_guess_difference_rad=initial_difference))
            if lower_hz < 50000:
                # The entire disturbance drives the sine mixer in both subband scores.
                for lo, hi in ((lower_hz, 50000), (50000, 300000)):
                    select = (f_hz >= lo) & (f_hz < hi)
                    ending = f"{lo/1000:g}_{hi/1000:g}_rad"
                    rows[-1][f"linear_rms_{ending}"] = band_rms(linear_full, select)
                    rows[-1][f"sine_rms_{ending}"] = band_rms(phase, select) if converged else np.nan
    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--loop", type=Path, default=OUT/"optimized_return.csv")
    parser.add_argument("--lower-khz", type=int, choices=[30, 50], default=50,
                        help="Lower edge of modeled disturbance and feedback bands (kHz)")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    tab = summarize_record(args.loop, Path.home()/"Downloads"/DOWNSAMPLED_RECORD, args.lower_khz*1000)
    name = "nonlinear_mixer_windows.csv" if args.lower_khz==50 else "nonlinear_mixer_windows_30_300.csv"
    tab.to_csv(args.output or args.loop.parent/name, index=False, float_format="%.9g")
    for (upper, scale, taper), batch in tab.groupby(["upper_input_kHz","scale","edge_taper"]):
        report = dict(upper_kHz=upper,scale=scale,edge_taper=taper,converged=int(batch.converged.sum()),windows=len(batch))
        for model in ("source", "linear", "sine"):
            quantity = f"{model}_rms_{args.lower_khz}_300_rad"
            vals = batch[quantity].to_numpy()
            report[quantity] = round(np.sqrt(np.mean(vals**2)),5)
        report["mean_slope_ratio"] = round(np.mean(batch.mean_local_slope_ratio.to_numpy()),5)
        report["pct_above_pi_over_2"] = round(100*np.mean(batch.fraction_above_pi_over_2.to_numpy()),4)
        print(report)

    # Compare with full-band I/Q recorded on the installed hardware. This
    # maximizes the mean slope over a constant mixer bias. Relative phase of
    # the analog mixer vs. digital I/Q is not calibrated in those captures.
    records = Path.home()/"Downloads"/"laser_iq_records"
    for path in sorted(records.glob("FLI 9 with RP_ch0_D4_20261209_03*.npz")):
        with np.load(path) as record:
            z = record["i_adc_counts"].astype(np.complex64)
            z.imag = record["q_adc_counts"]
        unit = z[abs(z) > 0]
        unit /= abs(unit)
        center = np.mean(unit, dtype=np.complex128)
        relative_cos = np.real(unit * np.exp(-1j*np.angle(center)))
        print("Historical full-band I/Q:", path.name, "centered mean slope", round(abs(center), 4),
              "percent outside ±π/2", round(100*np.mean(relative_cos < 0), 3))


if __name__ == "__main__":
    main()
