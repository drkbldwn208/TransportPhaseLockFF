"""Compare beat-frequency noise at the two feedback tones with the FALC bypassed."""
import csv
import json
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy import signal


DOWNLOADS = Path.home() / "Downloads"
OUT = Path(__file__).resolve().parent
LINE_HZ = (207_900, 209_700)
HALF_WIDTH_HZ = 400
CLOSED = DOWNLOADS / "FLI 9 compensation PI low-passed FPGA gain 0.5_ch0_D4_20261208_184913_667403.npz"
EARLIER = DOWNLOADS / "slow lock flat top beat_ch0_D4_20261208_173949_530270.npz"


def read_spectra(path):
    with np.load(path) as data:
        fs_hz = float(data["sample_rate_hz"])
        z = data["i_adc_counts"].astype(np.complex128)
        z.imag = data["q_adc_counts"]
        metadata = json.loads(data["metadata_json"].item())
    # A phase increment is the average beat frequency over one sampling interval.
    step_rad = np.angle(z[1:] * z[:-1].conj())
    fm_hz = step_rad * (fs_hz / (2 * np.pi))
    n_fft = round(0.016 * fs_hz)
    f_hz, density = signal.welch(fm_hz, fs_hz, window="hann", nperseg=n_fft,
                                 noverlap=n_fft // 2)
    # One Hann periodogram per 250 ms record checks narrower, stationary tones.
    # Padding the missing final phase difference gives bins on a common 4 Hz grid.
    fine_hz, fine_density = signal.periodogram(fm_hz, fs_hz, window="hann", nfft=len(z))
    band = (f_hz >= 203_000) & (f_hz <= 215_000)
    fine_band = (fine_hz >= 203_000) & (fine_hz <= 215_000)
    # Correct the finite averaging interval of the phase-difference discriminator.
    return (metadata["capture_start_utc"], np.max(abs(step_rad)) / np.pi,
            f_hz[band], density[band] / np.sinc(f_hz[band] / fs_hz)**2,
            fine_hz[fine_band], fine_density[fine_band] / np.sinc(fine_hz[fine_band] / fs_hz)**2)


def main():
    sweep = DOWNLOADS / "laser_iq_records"
    inputs = [(CLOSED, "Closed loop", None), (EARLIER, "Earlier slow lock", None)]
    for path in sorted(sweep.glob("slow lock only with *20261208*.npz")):
        drive_hz = float(re.search(r"with ([\d.]+) kHz", path.name)[1]) * 1e3
        inputs.append((path, f"{drive_hz / 1e3:g} kHz drive", drive_hz))
    assert len(inputs) == 12

    rows = []
    grouped_psd = {}
    closed_peaks_hz = {}
    for path, condition, drive_hz in inputs:
        utc, max_step_pi, f_hz, psd, fine_hz, fine_psd = read_spectra(path)
        grouped_psd.setdefault(condition, []).append(psd)
        df_hz = f_hz[1] - f_hz[0]
        for center_hz in LINE_HZ:
            offset_hz = abs(f_hz - center_hz)
            inside = offset_hz <= HALF_WIDTH_HZ
            # A nearby driven tone and the other feedback tone are excluded from
            # the continuum estimate. Band RMS retains all noise in the band.
            flank = (offset_hz >= 600) & (offset_hz <= 1300)
            if drive_hz is not None:
                flank &= abs(f_hz - drive_hz) > HALF_WIDTH_HZ
            idx = np.flatnonzero(inside)[np.argmax(psd[inside])]
            local_density = np.median(psd[flank])
            if path == CLOSED:
                sel = abs(fine_hz - center_hz) <= HALF_WIDTH_HZ
                closed_peaks_hz[center_hz] = fine_hz[sel][np.argmax(fine_psd[sel])]
            ref_hz = closed_peaks_hz[center_hz]
            ref_idx = np.argmin(abs(fine_hz - ref_hz))
            rows.append(dict(condition=condition, drive_Hz=drive_hz, center_Hz=center_hz,
                             half_width_Hz=HALF_WIDTH_HZ, included_bandwidth_Hz=inside.sum()*df_hz,
                             band_rms_including_noise_Hz=np.sqrt(psd[inside].sum()*df_hz),
                             peak_bin_Hz=f_hz[idx], peak_ASD_Hz_per_sqrtHz=np.sqrt(psd[idx]),
                             local_ASD_Hz_per_sqrtHz=np.sqrt(local_density),
                             peak_over_local_dB=10*np.log10(psd[idx]/local_density),
                             closed_peak_4Hz_bin_Hz=ref_hz,
                             ASD_in_closed_peak_4Hz_bin_Hz_per_sqrtHz=np.sqrt(fine_psd[ref_idx]),
                             max_abs_phase_step_over_pi=max_step_pi, capture_start_utc=utc,
                             source=str(path)))
    with (OUT / "residual_fm.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    conditions = [
        ("Closed loop", "Closed loop, FPGA gain 0.5", "#8e2348", "-"),
        ("Earlier slow lock", "Earlier slow lock, no tone listed", "#555b68", ":"),
        ("205 kHz drive", "205 kHz drive, FALC bypassed", "#007b85", "-"),
        ("213 kHz drive", "213 kHz drive, FALC bypassed", "#c67318", "--"),
    ]
    fig, (ax, rms_ax) = plt.subplots(1, 2, figsize=(11.5, 4.55),
                                     gridspec_kw={"width_ratios": [1.55, 1]})
    for j, (condition, label, color, style) in enumerate(conditions):
        # Pool repeat spectra in power. The right panel shows each repeat.
        asd = np.sqrt(np.mean(grouped_psd[condition], axis=0))
        ax.semilogy(f_hz/1e3, asd, color=color, ls=style, lw=1.55, label=label)
        for i, center_hz in enumerate(LINE_HZ):
            rms_khz = [r["band_rms_including_noise_Hz"]/1e3 for r in rows
                       if r["condition"] == condition and r["center_Hz"] == center_hz]
            xpos = i + (j - 1.5)*0.11 + (np.arange(len(rms_khz)) - (len(rms_khz)-1)/2)*0.038
            rms_ax.scatter(xpos, rms_khz, color=color, marker=["D", "s", "o", "^"][j],
                           s=36, linewidths=0.4, edgecolors="white", zorder=4)
    for center_hz in LINE_HZ:
        ax.axvspan((center_hz-HALF_WIDTH_HZ)/1e3, (center_hz+HALF_WIDTH_HZ)/1e3,
                   color="k", alpha=.055, lw=0, zorder=0)
    ax.set(title="Beat-frequency spectrum", xlabel="Fourier frequency (kHz)",
           ylabel="FM amplitude density (Hz/√Hz)", xlim=(204.2, 213.8))
    rms_ax.set(title="Total FM in the shaded bands", xlabel="Band center (kHz)",
               ylabel="Band-integrated FM (kHz RMS)", yscale="log", ylim=(3, 145),
               xlim=(-.45, 1.45), xticks=[0, 1], xticklabels=["207.9", "209.7"])
    for axis in (ax, rms_ax):
        axis.spines[["right", "top"]].set_visible(False)
        axis.grid(axis="y", which="major", alpha=.25)
    ax.legend(loc="upper left", bbox_to_anchor=(-.02, -.18), ncols=2, fontsize=9, frameon=False)
    fig.subplots_adjust(left=.075, right=.98, top=.9, bottom=.26, wspace=.28)
    fig.savefig(OUT / "residual_fm.png", dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    main()
