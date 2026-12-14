"""Compare FLI 9 / intermediate-electrode controllers at equal gain robustness.

The disturbances are two phase PSDs measured with the slow lock alone. The
calculation assumes small phase deviations, correct mixer polarity and the MON
calibration for FALC MAIN. The 30–800 kHz gain guard is band-limited. Check the
unmeasured tails, and the slower feedback paths, before increasing analog gain.
"""
from pathlib import Path
import sys

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
DATA = HERE.parent
PROJECT = DATA.parent
FIT = DATA / "eom_inverse_20261211"
OPT = FIT / "noise_optimized"
sys.path.insert(0, str(OPT))
from optimize_loop import complete_optical_grid, edge_rows, installed_response, sweep_rows
from nyquist_bandwidth import unit_return
from modal_design import response
sys.path.insert(0, str(PROJECT / "red_pitaya_eom_controller"))
from coefficients import design as balanced_coefficients


def measured_plants():
    # Low-frequency and high-frequency edges use FALC MON calibration out
    # to its last measured frequency (800 kHz). Dense broadband curves splice
    # the Dec 11 validated fits only between 50 and 580 kHz.
    raw = next((FIT / "raw").glob("optical*.csv"))
    f_edge, h_edge = edge_rows((1, 2, 3))
    low = pd.Series(h_edge[f_edge < 50e3], index=f_edge[f_edge < 50e3]).groupby(level=0).mean()
    grid_hz = np.arange(30e3, 580001., 25.)
    low_model = np.interp(grid_hz[grid_hz < 50e3], np.r_[low.index, 5e4],
                          np.r_[low.values, complete_optical_grid(np.array([5e4]))])
    h_grid = np.r_[low_model, complete_optical_grid(grid_hz[grid_hz >= 50e3])]
    plants = {"Dec 11 fitted grid": (grid_hz, h_grid)}
    for day, path in (("Dec 10", next((DATA / "eom_sweep_20261210").glob("optical_bypass*.csv"))),
                      ("Dec 11", raw)):
        for rep in range(1, 5):
            f, h = sweep_rows(path, (rep,))
            if day == "Dec 11":
                fe, he = edge_rows((rep,))
                f, h = np.r_[f, fe], np.r_[h, he]
            if len(f):
                plants[f"{day} rep {rep}"] = f, h
    latest = next((DATA / "eom_electrodes_20261213/raw").glob("custom_150*.csv"))
    df = pd.read_csv(latest)
    df = df[df.valid & df["flags"].fillna("").eq("")]
    for (direction, rep), rows in df.groupby(["direction", "repeat"]):
        f = rows.frequency_hz.to_numpy()
        fm = (rows.fm_real_hz_per_v + 1j * rows.fm_imag_hz_per_v).to_numpy()
        plants[f"Dec 13 {direction} rep {rep}"] = f, unit_return(f, fm, None)
    # Separate stress test: translate the observed optical cluster by 0.5 kHz
    # while preserving the frequencies of every electronic pole and delay.
    # This tests tolerance to drift; the shift is an assumption.
    local = (grid_hz >= 195e3) & (grid_hz <= 235e3)
    f = grid_hz[local]
    conversion = unit_return(f, np.ones_like(f), None)
    optical_fm_hz_v = h_grid[local] / conversion
    for shift_hz in (-500., 500.):
        shifted_f = f + shift_hz
        plants[f"cluster shifted {shift_hz:+.0f} Hz"] = (
            shifted_f, unit_return(shifted_f, optical_fm_hz_v, None))
    return plants


def gain_cap(f_hz, unit_loop, extra_delay_s):
    """First gain reaching |1+L|=0.5 under gain, phase and delay errors.

    Increasing gain multiplies a complex return ray from the origin. Rotate
    each ray toward -1 by the largest error allowed at that frequency. Solve
    the first positive circle intersection, then reserve 2 dB of gain error.
    """
    magnitude = abs(unit_loop)
    # Angular distance to the negative real axis. The residual angle at worst
    # is zero for rays already within the allowed sector of the critical ray.
    angle = np.angle(-unit_loop)
    worst_angle = np.maximum(0., abs(angle) - np.deg2rad(10) - 2*np.pi*f_hz*extra_delay_s)
    c = np.cos(worst_angle)
    use = (c >= np.sqrt(0.75)) & (magnitude > 0)
    cap = np.full(magnitude.shape, np.inf)
    cap[use] = .75 / (magnitude[use] * (c[use] + np.sqrt(c[use]**2 - .75))) / 10**(2/20)
    i = np.argmin(cap)
    return cap[i], f_hz[i]


def compare(controllers, plants):
    summary, guards, noise, spots, crossings = [], [], [], [], []
    psd = pd.read_csv(OPT / "measured_phase_psd.csv")
    df_hz = np.median(np.diff(psd.frequency_hz))
    band = psd.frequency_hz.between(30e3, 580e3)
    freq_hz = psd.frequency_hz.to_numpy()[band]
    fg, hg = plants["Dec 11 fitted grid"]
    # Optical response above 580 kHz has no dense validated pole fit. Use the
    # complex average of the individual good measurements for this projection.
    edge_f, edge_h = edge_rows((1, 2, 3, 4))
    hi = edge_f > fg.max()
    hi_mean = pd.Series(edge_h[hi], index=edge_f[hi]).groupby(level=0).mean()
    f_margin = np.r_[fg, hi_mean.index]
    h_margin = np.r_[hg, hi_mean.values]
    optical = np.interp(freq_hz, fg, hg)
    for name, eq in controllers.items():
        limits = []
        stop_limits = []
        for tag, (f, h) in plants.items():
            unit_loop = eq(f)*h
            stop = (f.round() >= 205e3) & (f.round() <= 225e3)
            if np.any(stop):
                i = np.argmax(abs(unit_loop[stop]))
                stop_cap = .25/(10**(.1)*abs(unit_loop[stop][i]))
                stop_limits.append((stop_cap, f[stop][i], tag))
            for delay_ns in (0., 20.):
                cap, critical_f = gain_cap(f, unit_loop, delay_ns*1e-9)
                guards.append([name, tag, delay_ns, cap, critical_f/1e3])
                if delay_ns == 20.:
                    limits.append((cap, critical_f, tag))
        cap, critical_f, tag = min(limits)
        stop_cap, stop_freq, stop_tag = min(stop_limits)
        gain = .98 * (min(cap, stop_cap) if name == "new notch" else cap)
        # The first nominal linear oscillation encountered on raising the gain
        # requires an actual negative-real-axis crossing. This is a distinct
        # question from promising small peaking under parameter variation.
        nominal = eq(f_margin)*h_margin
        between = np.flatnonzero(nominal.imag[1:]*nominal.imag[:-1] < 0)
        phase_zeros = []
        for i in between:
            frac = -nominal.imag[i]/(nominal.imag[i+1]-nominal.imag[i])
            real = nominal.real[i] + frac*(nominal.real[i+1]-nominal.real[i])
            if real < 0:
                freq = f_margin[i] + frac*(f_margin[i+1]-f_margin[i])
                phase_zeros.append((-1/real, freq))
        marginal_gain, ringing_hz = min(phase_zeros, default=(np.inf, np.nan))
        # All shapes are operated at the same fraction of their robust limit.
        # Gains are FALC MON/error magnitudes at 200 kHz, per original cal.
        loop = gain * eq(freq_hz) * optical
        summary.append([name, gain, cap, critical_f/1e3, tag, stop_cap, stop_freq/1e3,
                        stop_tag, .25*gain/stop_cap, marginal_gain, ringing_hz/1e3])
        for record in ("slow_train", "slow_holdout"):
            for lo, hi in [(30, 50), (50, 100), (100, 175), (175, 200), (200, 225),
                           (225, 300), (50, 300), (30, 300), (300, 580)]:
                use = (freq_hz >= lo*1e3) & (freq_hz < hi*1e3)
                weight = psd[record].to_numpy()[band][use]*df_hz
                rms_rad = np.sqrt(np.sum(weight / abs(1 + loop[use])**2))
                noise.append([name, record, lo, hi, np.sqrt(weight.sum()), rms_rad])
        # Use the dense grid for the very narrow cluster, not the PSD bins.
        dense_loop = gain * eq(fg)*hg
        gain_db = 20*np.log10(abs(dense_loop))
        for i in np.flatnonzero(np.signbit(gain_db[1:]) != np.signbit(gain_db[:-1])):
            frac = -gain_db[i]/(gain_db[i+1]-gain_db[i])
            crossing_khz = (fg[i] + frac*(fg[i+1]-fg[i]))/1e3
            crossings.append([name, crossing_khz, "down" if gain_db[i] > 0 else "up"])
        for f in [50, 100, 150, 175, 190, 207.925, 209.75, 213.05, 220, 225, 250, 275, 300, 400]:
            h = np.interp(f*1e3, fg, dense_loop)
            spots.append([name, f, 20*np.log10(abs(h)), 20*np.log10(abs(1+h))])
    tables = {
        "validation_gain": (summary, ["controller", "operating_gain_V_V", "cap_V_V", "limiting_kHz",
                                      "dataset", "stop_cap_V_V", "stop_limit_kHz", "stop_dataset",
                                      "worst_205_225kHz_return_with_gain_uncertainty",
                                      "nominal_first_marginal_gain_V_V", "nominal_marginal_kHz"]),
        "validation_by_sweep": (guards, ["controller", "dataset", "extra_delay_error_ns", "cap_V_V", "limiting_kHz"]),
        "validation_noise": (noise, ["controller", "noise_record", "low_kHz", "high_kHz", "fast_open_rad_rms", "closed_rad_rms"]),
        "validation_rejection": (spots, ["controller", "frequency_kHz", "return_gain_dB", "disturbance_rejection_dB"]),
        "validation_crossings": (crossings, ["controller", "frequency_kHz", "direction"]),
    }
    for name, (data, columns) in tables.items():
        pd.DataFrame(data, columns=columns).to_csv(HERE / (name+".csv"), index=False, float_format="%.7g")
    return pd.DataFrame(summary, columns=tables["validation_gain"][1])


if __name__ == "__main__":
    shape, modes, direct, frac = balanced_coefficients()
    plants = measured_plants()
    controllers = {"legacy": installed_response,
                   "balanced": lambda f: response(f, modes, direct, frac)}
    from make_coefficients import mode_parameters
    shape = pd.read_csv(HERE / "controller_settings.csv").iloc[0, :11].to_numpy()
    candidate = mode_parameters(shape)
    controllers["new notch"] = lambda f: response(f, *candidate)
    print(compare(controllers, plants).to_string(index=False))
