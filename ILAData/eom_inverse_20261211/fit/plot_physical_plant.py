"""RP detector path and measured preamp-to-optical actuator, referred to phase (rad/V)."""
from pathlib import Path
import hashlib

import numpy as np
import pandas as pd
from scipy import signal
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent
FS_HZ = 31.25e6
RP_DELAY_S = 220e-9  # Total measured bypass latency, including the shared RTL transport.
SOS_FILE = ROOT / "inverse_sos.csv"
assert hashlib.sha256(SOS_FILE.read_bytes()).hexdigest() == (
    "4d80f324dcf55f58c36f7a213ebb5bd0f80730b67a8f5e7b34549bae4d104a6f"
)
sos = pd.read_csv(SOS_FILE).to_numpy()


def physical_plant(source, f_hz, fm_hz_per_v):
    """Actual optical angle for a voltage command; assumes unit analog RP voltage gain."""
    f_hz = np.asarray(f_hz)
    # d(phi)/dt = 2*pi*delta_nu leaves a factor of 1/(j*f), not 1/(j*2*pi*f).
    bypass = np.asarray(fm_hz_per_v) / (1j * f_hz) * np.exp(-2j*np.pi*f_hz*RP_DELAY_S)
    _, slow = signal.sosfreqz(sos, worN=f_hz, fs=FS_HZ)
    box = (np.sinc(f_hz/FS_HZ) / np.sinc(f_hz/(4*FS_HZ)))**2
    corrected = bypass * (1 + box * (slow - 1))
    data = pd.DataFrame({"source": source, "frequency_hz": f_hz})
    for label, h in [("bypass", bypass), ("corrected", corrected)]:
        data[f"{label}_real_rad_per_v"] = h.real
        data[f"{label}_imag_rad_per_v"] = h.imag
        data[f"{label}_gain_rad_per_v"] = np.abs(h)
        data[f"{label}_phase_deg"] = np.angle(h, deg=True)
        if source == "cluster_fit":
            phase = np.rad2deg(np.unwrap(np.angle(h)))
            i = np.argmin(np.abs(f_hz - 200e3))
            phase -= 360 * np.round((phase[i] + 120)/360)
            data[f"{label}_phase_continuous_deg"] = phase
    return data


def negative_real_crossings(data, label):
    """Interpolate angles where positive scalar electronics would make the return exactly negative."""
    h = (data[f"{label}_real_rad_per_v"] + 1j*data[f"{label}_imag_rad_per_v"]).to_numpy()
    f = data.frequency_hz.to_numpy()
    points = []
    for i in np.flatnonzero(h[:-1].imag*h[1:].imag < 0):
        a = -h[i].imag / (h[i+1]-h[i]).imag
        gain = -(h[i] + a*(h[i+1]-h[i])).real
        if gain > 0:
            points.append((f[i] + a*(f[i+1]-f[i]), gain))
    return points


def main():
    scan_file = next((ROOT / "raw").glob("optical*.csv"))
    raw = pd.read_csv(scan_file)
    good = raw.loc[raw["valid"] & raw["flags"].fillna("").eq("")].copy()
    inputs = {}
    for tag, select in [("train_mean", good["repeat"] <= 3), ("heldout_4", good["repeat"] == 4)]:
        g = good.loc[select].groupby("frequency_hz").mean(numeric_only=True).reset_index()
        inputs[tag] = physical_plant(tag, g.frequency_hz, g.fm_real_hz_per_v + 1j*g.fm_imag_hz_per_v)

    fits = pd.read_csv(OUT / "local_fit_curves.csv")
    region = fits[fits.band == "cluster"].sort_values("frequency_hz")
    inputs["cluster_fit"] = physical_plant(
        "cluster_fit", region.frequency_hz,
        (region.fit_real_MHz_V + 1j*region.fit_imag_MHz_V) * 1e6)
    pd.concat(inputs.values(), ignore_index=True).to_csv(OUT / "physical_phase_plant.csv", index=False)

    fig, ax = plt.subplots(2, 2, figsize=(12.0, 6.7), sharex="col", layout="constrained")
    measured, cluster = inputs["train_mean"], inputs["cluster_fit"]
    held = inputs["heldout_4"]
    for label, color, legend in [("bypass", "#7d4a0a", "RP bypass"), ("corrected", "#00739d", "With inverse")]:
        x = measured.frequency_hz / 1e3
        ax[0, 0].plot(x, measured[f"{label}_gain_rad_per_v"], ".", ms=2.5, alpha=.65, color=color, label=legend)
        ax[1, 0].plot(x, measured[f"{label}_phase_deg"], ".", ms=2.5, alpha=.65, color=color)
        local = (held.frequency_hz >= 195e3) & (held.frequency_hz <= 235e3)
        f_held = held.loc[local, "frequency_hz"].to_numpy()
        cont = cluster[f"{label}_phase_continuous_deg"]
        track = np.interp(f_held, cluster.frequency_hz, cont)
        samples = held.loc[local, f"{label}_phase_deg"].to_numpy()
        nearest = samples + 360*np.round((track-samples)/360)
        ax[0, 1].plot(f_held/1e3, held.loc[local, f"{label}_gain_rad_per_v"], ".",
                      color=color, ms=2, alpha=.36)
        ax[1, 1].plot(f_held/1e3, nearest, ".", color=color, ms=2, alpha=.36)
        ax[0, 1].plot(cluster.frequency_hz/1e3, cluster[f"{label}_gain_rad_per_v"],
                      color=color, lw=1.8, label=legend)
        ax[1, 1].plot(cluster.frequency_hz/1e3, cont, color=color, lw=1.8)
        for fcross, gain in negative_real_crossings(cluster, label):
            print(f"{label:12s} {fcross/1e3:.3f} kHz |H|={gain:.2f} rad/V, K={1/gain:.3f} V/rad")
    ax[0,0].set_title("Measured broadband response · repeats 1–3")
    ax[0,1].set_title("Resonance cluster · fit and held-out repeat 4")
    for a in ax[0]:
        a.set_yscale("log")
        a.set_ylabel("Optical phase gain (rad/V)")
        a.legend(loc="best")
    ax[0,0].set_xlim(measured.frequency_hz.min()/1e3*.97, measured.frequency_hz.max()/1e3*1.04)
    ax[0,0].set_xscale("log")
    ax[0,1].set_xlim(195,235)
    ax[1,0].set_ylabel("Phase (degrees, wrapped)")
    ax[1,0].set_ylim(-189,189)
    ax[1,0].set_yticks([-180,-90,0,90,180])
    ax[1,1].set_ylabel("Phase (degrees, unwrapped)")
    ax[1,1].set_yticks([-540,-450,-360,-270,-180,-90,0])
    ax[1,1].set_ylim(-550,35)
    ax[1,1].axhline(-180,color=".35",ls="--",lw=1)
    for a in ax.flat:
        a.grid(alpha=.22,which="both")
    for a in ax[1]:
        a.set_xlabel("Modulation frequency (kHz)")
    fig.suptitle("Red Pitaya + intermediate EOM actuator · 220 ns total RP latency · excludes FALC and mixer slope",
                 fontsize=13)
    fig.savefig(OUT / "physical_phase_plant.png", dpi=180)


if __name__ == "__main__":
    main()
