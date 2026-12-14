"""Estimate detector, RP OUT1 and FALC MAIN RMS voltages from the optical disturbance."""
from pathlib import Path
import sys

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "interpretation"))
from composite_phase_noise import frequency_noise
from nyquist_bandwidth import MIXER_V_PER_RAD, RP_BYPASS_V_PER_V, RP_DELAY_S, SCAN, falc_shape
from optimize_loop import controller_transfer, gain_limit, installed_response


def check_edge_bands(folder, total_gain):
    """Use additional optical points below/above the fitted 50–580 kHz range."""
    settings = pd.read_csv(folder / "controller_settings.csv").iloc[0]
    gain = settings.falc_gain_200_V_V
    raw = pd.read_csv(next((SCAN / "raw").glob("*.csv")))
    raw = raw[raw.valid & raw["flags"].fillna("").eq("")].copy()
    raw["f_hz"] = raw.frequency_hz.round().astype(int)
    raw["fm_hz_v"] = raw.fm_real_hz_per_v + 1j*raw.fm_imag_hz_per_v
    before = raw.groupby("f_hz").fm_hz_v
    means = before.mean()
    # Electrical calibration of FALC FLI 9 MAIN inferred from MON/error.
    cal = pd.read_csv(SCAN.parent / "hybrid_engagement_20261207/fli/closed_loop_injection/falc_inverting_60khz/gain_step/ALL0108_electrical.csv")
    centers_hz = np.r_[np.arange(30, 51, 5), 200, np.arange(580, 801, 5)] * 1000.
    mag_db, phase = [], []
    for center_hz in centers_hz:
        section = cal[abs(cal.frequency_hz - center_hz) <= 10000]
        reliable = section[section.coherence >= 0.6]
        use = reliable if len(reliable) else section
        mag_db.append(use.gain_db.median())
        phase.append(use.phase_deg.median())
    magnitude = 10**((np.array(mag_db)-mag_db[list(centers_hz).index(200000.)])/20)
    unit_falc = magnitude * np.exp(1j*np.deg2rad(phase))
    # The two overlapping endpoints must match the calibration in the in-band model.
    np.testing.assert_allclose(unit_falc[np.isin(centers_hz, [50000.,580000.])],
                               falc_shape(np.array([50000.,580000.])), atol=1e-6)
    rows, residual_rows = [], []
    sources = sorted((Path.home() / "Downloads").glob("FreqLockOnly_ch0_D5_20261206_*.npz"))
    noise = {path.stem: frequency_noise(path)[::2] for path in sources}
    for lo_khz, hi_khz in [(30,50), (580,800)]:
        for label, freqs, fm in [("mean", means.index.to_numpy(), means.to_numpy()),
                                 ("individual", raw.f_hz.to_numpy(), raw.fm_hz_v.to_numpy())]:
            include = (freqs >= lo_khz*1000) & (freqs <= hi_khz*1000)
            f_hz, h_hz_per_v = freqs[include], fm[include]
            falc = np.interp(f_hz, centers_hz, unit_falc)
            base = (MIXER_V_PER_RAD * RP_BYPASS_V_PER_V * falc * h_hz_per_v / (1j*f_hz)
                    * np.exp(-2j*np.pi*f_hz*RP_DELAY_S))
            loop = base * total_gain(f_hz)
            nominal_s = 1 / abs(1+loop)
            k_peak = np.argmax(nominal_s)
            robust_cap = gain_limit(loop/gain)
            rows.append([lo_khz,hi_khz,label,len(f_hz),abs(loop).max(),np.max(nominal_s),
                         f_hz[k_peak]/1000,gain,robust_cap])
            if label == "mean":
                # Same old-filter operating-gain scenario as optimize_loop.py.
                installed_s = 1 / abs(1 + 0.239715 * base * installed_response(f_hz))
                for capture, (noise_hz, open_psd) in noise.items():
                    band = ((noise_hz>=f_hz.min()) & (noise_hz<f_hz.max()))
                    phase_power = open_psd[band] * (noise_hz[1]-noise_hz[0])
                    s2 = np.interp(noise_hz[band], f_hz, nominal_s**2)
                    old_s2 = np.interp(noise_hz[band], f_hz, installed_s**2)
                    residual_rows.append([capture, f_hz.min()/1000, f_hz.max()/1000,
                                          np.sqrt(phase_power.sum()), np.sqrt(np.sum(phase_power*s2)),
                                          np.sqrt(np.sum(phase_power*old_s2))])
    edges = pd.DataFrame(rows, columns=["lo_kHz","hi_kHz","data","points","max_loop_magnitude",
                          "peak_S","peak_S_kHz","candidate_gain_V_V","gain_limit_with_uncertainty_V_V"])
    edges.to_csv(folder / "edge_check.csv",index=False,float_format="%.8g")
    print(edges.to_string(index=False))
    residual = pd.DataFrame(residual_rows, columns=["capture","lo_kHz","hi_kHz",
                              "measured_open_rms_rad","predicted_closed_rms_rad",
                              "predicted_installed_K02397_rms_rad"])
    residual.to_csv(folder / "edge_noise.csv",index=False,float_format="%.8g")
    print(residual.to_string(index=False))


def main(folder, total_gain):
    design = pd.read_csv(folder / "optimized_return.csv")
    f_hz = design.frequency_hz.to_numpy()
    loop = (design.loop_real + 1j * design.loop_imag).to_numpy()
    rp = (design.rp_real + 1j * design.rp_imag).to_numpy()
    gain_200_v_v = design.falc_gain_200_V_V.iloc[0]
    np.testing.assert_allclose(gain_200_v_v * rp, total_gain(f_hz), rtol=1e-6)
    rp_gain = abs(rp) * RP_BYPASS_V_PER_V
    falc_gain = gain_200_v_v * abs(falc_shape(f_hz))
    # Refer the phase disturbance to each node, in volts per radian at that frequency.
    sensitivity = 1 / (1 + loop)
    optical_rad = abs(sensitivity)
    mixer_volts = MIXER_V_PER_RAD * optical_rad
    out1_volts = mixer_volts * rp_gain
    main_volts = out1_volts * falc_gain
    # Additive mixer noise feeds the actual optical phase via complementary sensitivity.
    mixer_noise_to_optical = abs(loop * sensitivity) / MIXER_V_PER_RAD
    rows = []
    sources = sorted((Path.home() / "Downloads").glob("FreqLockOnly_ch0_D5_20261206_*.npz"))
    assert len(sources) == 2
    for filename in sources:
        noise_hz, _, open_phase_psd = frequency_noise(filename)
        df_hz = noise_hz[1] - noise_hz[0]
        for lo_khz, hi_khz in [(int(min(f_hz)/1000), 300), (50, 580)]:
            band = (noise_hz >= lo_khz*1e3) & (noise_hz < hi_khz*1e3)
            freq = noise_hz[band]
            assert freq.min() >= f_hz.min() and freq.max() <= f_hz.max()
            power_per_bin = open_phase_psd[band] * df_hz
            rms = [np.sqrt(np.sum(power_per_bin * np.interp(freq, f_hz, h**2)))
                   for h in (optical_rad, mixer_volts, out1_volts, main_volts)]
            noise_gain = np.sqrt(np.sum(np.interp(freq, f_hz, mixer_noise_to_optical**2))*df_hz)
            # Input voltage ASD at which the additive sensor contribution equals
            # 10 percent of the predicted optical phase variance in this band.
            max_sensor_asd = np.sqrt(0.1) * rms[0] / noise_gain
            rows.append([filename.stem, lo_khz, hi_khz, *rms, max_sensor_asd])
    out = pd.DataFrame(rows, columns=["capture", "lo_kHz", "hi_kHz", "optical_rad_rms",
                        "mixer_V_rms", "rp_out1_V_rms", "falc_main_V_rms",
                        "sensor_asd_for_10pct_variance_V_per_sqrtHz"])
    out.to_csv(folder / "drive_check.csv", index=False, float_format="%.8g")
    print(out.to_string(index=False))


if __name__ == "__main__":
    folder = HERE
    if "--wideband" in sys.argv:
        from wideband.optimize_wide import controller_transfer
        folder = HERE / "wideband"
    elif "--balanced" in sys.argv:
        from balanced.balanced import controller_transfer
        folder = HERE / "balanced"
    main(folder, controller_transfer)
    check_edge_bands(folder, controller_transfer)
