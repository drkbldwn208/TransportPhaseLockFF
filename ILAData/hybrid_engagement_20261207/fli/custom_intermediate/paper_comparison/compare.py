"""Compare optical phase-noise densities with the primary loop in Müller et al. Fig. 4."""
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.signal import welch, periodogram
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

out = Path(__file__).resolve().parent
paper = pd.read_csv(out.parents[2]/"matched/paper_compare/muller_equivalent_mixer_voltage.csv")
primary = paper[paper.trace == "main optical lock"]
downloads = Path.home()/"Downloads"
stamps = ["045258_091359", "045305_211015", "045312_399474"]
fig, ax = plt.subplots(figsize=(9.4,4.8), layout="constrained")
all_psd = []
quiet_psd = []
for stamp in stamps:
    path, = downloads.glob(f"custom amplifier*{stamp}.npz")
    with np.load(path) as data:
        z = data["i_adc_counts"].astype(complex)
        z.imag = data["q_adc_counts"]
        fs_hz = float(data["sample_rate_hz"])
    phase = np.unwrap(np.angle(z*np.exp(-1j*np.angle(np.mean(z/abs(z))))))
    f_all, dp_psd = welch(np.diff(phase), fs_hz, nperseg=65536)
    f_all = f_all[1:]
    s_all = dp_psd[1:]/(2*np.sin(np.pi*f_all/fs_hz))**2
    all_psd.append(s_all)

    turns = phase/(2*np.pi)
    wells = np.rint(turns)
    visits = np.flatnonzero(abs(turns-wells) < 0.1)
    events = visits[1:][np.diff(wells[visits]) != 0]
    n = round(.004*fs_hz)
    selected = []
    for start in range(0, len(z)-n+1, n//2):
        interval = phase[start:start+n]
        if np.ptp(interval) >= 2*np.pi or np.any((events >= start) & (events < start+n)):
            continue
        f_quiet, s = periodogram(interval, fs_hz, window="hann")
        selected.append(s)
    quiet_psd.append(np.mean(selected,axis=0))
    def integrated(spectrum,f,lo,hi):
        take = (f>=lo)&(f<=hi)
        return np.sqrt(spectrum[take].sum()*(f[1]-f[0]))
    print(stamp,len(selected),"quiet 1–10 kHz",integrated(quiet_psd[-1],f_quiet,1e3,10e3),
          "full 130–993 kHz",integrated(s_all,f_all,130e3,993e3))

# Bin in linear power for readability. Keep individual paper segments disjoint.
def show_iq(f, spectra, label, color):
    edges = np.geomspace(950,1.1e6,420)
    centers, means = [], []
    s = np.mean(spectra,axis=0)
    for lo,hi in zip(edges,edges[1:]):
        select = (f>=lo)&(f<hi)
        if select.any():
            centers.append(np.mean(f[select]))
            means.append(10*np.log10(np.mean(s[select])/2))
    ax.semilogx(centers,means,color=color,lw=1.7,label=label)
show_iq(f_all,all_psd,"Your full records, including windings","#b56234")
show_iq(f_quiet,quiet_psd,"Your selected 4 ms intervals without windings","#187c73")
for k,(_,seg) in enumerate(primary.groupby("vector_segment")):
    ax.semilogx(seg.offset_hz,seg.ssb_dbc_per_hz,color="#334964",lw=1.2,
                label="Müller primary optical PLL, Fig. 4" if k==0 else None)
ax.set(xlim=(1e3,1.1e6),ylim=(-145,-10), xlabel="Fourier offset (Hz)",
       ylabel="Phase-noise density, 10 log₁₀(Sφ/2) (dB/Hz)",
       title="Residual beat phase on the same Fourier-frequency scale")
ax.legend(frameon=False, fontsize=9)
ax.grid(axis="y",alpha=.22)
ax.spines[["top","right"]].set_visible(False)
fig.savefig(out/"comparison.png",dpi=175)
