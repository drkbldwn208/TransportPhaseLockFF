"""Test a causal notch against the measured optical plant, with the existing RP delay."""
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from composite_phase_noise import frequency_noise
from fli9_near_threshold import optical_plant, unity_crossings
from gain_headroom import HERE, SCAN, fld9, installed_response, sensitivity_limit
from nyquist_bandwidth import first_gain_at_minus_one, unit_return


def notch(f_hz, center_khz, pole_bandwidth_khz, center_depth_db):
    # Bilinear second-order RP biquad at the correction update rate. DC and
    # Nyquist gain are unity; the imaginary coefficient sets damping.
    fs_hz = 31.25e6
    normalized = np.tan(np.pi*f_hz/fs_hz) / np.tan(np.pi*center_khz*1e3/fs_hz)
    damping = 1j*normalized*pole_bandwidth_khz/center_khz
    real_part = 1-normalized**2
    return (real_part + damping*10**(-center_depth_db/20))/(real_part + damping)


def main():
    f_hz = np.arange(50000., 580001., 25.)
    measured = pd.read_csv(SCAN / "qc/frequency_quality.csv")
    measured = measured[(measured.n_valid > 0) & measured.frequency_hz.between(f_hz[0], f_hz[-1])]
    measured_hz = measured.frequency_hz.to_numpy()
    hm = (measured.real_MHz_per_V + 1j*measured.imag_MHz_per_V).to_numpy()*1e6
    fitted_unit = unit_return(f_hz, optical_plant(f_hz), None)
    measured_unit = unit_return(measured_hz, hm, None)
    installed = installed_response(f_hz)
    measured_installed = installed_response(measured_hz)
    sources = sorted((Path.home() / "Downloads").glob("FreqLockOnly_ch0_D5_20261206_*.npz"))
    assert len(sources) == 2
    spectra = []
    for path in sources:
        noise_hz, _, psd = frequency_noise(path)
        spectra.append(psd)
    band = (noise_hz >= 50000) & (noise_hz < 300000)
    phase_power = np.mean(spectra,axis=0)[band] * (noise_hz[1]-noise_hz[0])
    noise_hz = noise_hz[band]
    rows = []
    # Broad tuning grid; stability/rejection evaluated in the characterized band only.
    choices = [(215., 30., 0.)] + list(product(
        [208., 212., 216., 220.], [12., 24., 48., 80.], [12., 20., 30.]))
    for base, use_lead in product(["installed", "bypass"], [False, True]):
        x = fitted_unit.copy()
        xm = measured_unit.copy()
        if base == "installed":
            x *= installed
            xm *= measured_installed
        if use_lead:
            x *= fld9(f_hz)
            xm *= fld9(measured_hz)
        for center, bw, depth in choices:
            # Effective series response. Assumes no extra pipeline delay.
            lf = x * notch(f_hz, center, bw, depth)
            lm = xm * notch(measured_hz, center, bw, depth)
            gain, limiting_hz = min(sensitivity_limit(f_hz,lf), sensitivity_limit(measured_hz,lm))
            loop = gain*lf
            residual_gain = 1/abs(1+loop)
            crossings = [fc for fc,direction in unity_crossings(f_hz,loop) if direction == "down"]
            marginal_gain, marginal_hz = first_gain_at_minus_one(f_hz,lf)
            rms = np.sqrt(np.sum(phase_power*np.interp(noise_hz,f_hz,residual_gain**2)))
            i300 = np.searchsorted(f_hz,300000.)
            rows.append([base,use_lead,center,bw,depth,gain,limiting_hz/1e3,marginal_gain,marginal_hz/1e3,
                         crossings[-1]/1e3 if crossings else np.nan,abs(loop[i300]),
                         -20*np.log10(residual_gain[i300]),rms])
    columns = ["RP_base","FLD9","center_kHz","pole_bandwidth_kHz","depth_dB","gain_V_V",
               "peak_limit_kHz","first_marginal_gain_V_V","marginal_kHz","last_downcross_kHz",
               "absL_300k","rejection_300k_dB","rms_50_300_rad"]
    result = pd.DataFrame(rows,columns=columns)
    result.to_csv(HERE / "band_notch_test.csv",index=False,float_format="%.7g")
    fig, axes = plt.subplots(2, 1, figsize=(9, 5.8), layout="constrained", sharex=True)
    for label, base, lead, center, width, depth, color in [
        ("Installed, FLI 9", "installed", False, 215, 30, 0, "#865229"),
        ("Installed + notch, FLI 9", "installed", False, 212, 12, 12, "#475960"),
        ("Single notch, FLI 9 + FLD 9", "bypass", True, 212, 80, 20, "#006f8e")
    ]:
        row = result[(result.RP_base == base) & (result.FLD9 == lead) & (result.center_kHz == center)
                     & (result.pole_bandwidth_kHz == width) & (result.depth_dB == depth)].iloc[0]
        loop = row.gain_V_V * fitted_unit * notch(f_hz,center,width,depth)
        if base == "installed":
            loop *= installed
        if lead:
            loop *= fld9(f_hz)
        axes[0].semilogx(f_hz/1000, 20*np.log10(abs(loop)), label=label, color=color)
        axes[1].semilogx(f_hz/1000, 20*np.log10(abs(1+loop)), label=label, color=color)
    for ax in axes:
        ax.axhline(0,color="0.45",lw=0.8)
        ax.grid(alpha=0.22)
        ax.set_xlim(50,580)
        ticks = [50,75,100,150,200,250,300,400,580]
        ax.set_xticks(ticks,[str(t) for t in ticks])
    axes[0].legend(fontsize=8.5)
    axes[0].set_ylabel("Return gain (dB)")
    axes[1].set(xlabel="Frequency (kHz)",ylabel="Disturbance rejection (dB)\npositive = quieter")
    fig.suptitle("Predicted composite phase loop at the same +6 dB disturbance peaking limit")
    fig.savefig(HERE / "band_notch_test.png",dpi=150)
    print("Fast-loop-open phase (rad rms):", np.sqrt(np.sum(phase_power)))
    for key, group in result.groupby(["RP_base","FLD9"]):
        print(key)
        print(group.loc[[group.index[0],group.rejection_300k_dB.idxmax(),group.rms_50_300_rad.idxmin(),
                         group.last_downcross_kHz.idxmax()]].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
