"""Convert Müller et al. Fig. 4 SSB phase noise to voltage at this mixer zero.

Run with the arXiv v2 PDF as the first argument and ALL0022/F0022CH3.CSV
as the second. The plot digitizes the vector trace from the main axes. The
two band-integrated values in the text come from the authors' quoted values.
"""
import csv
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.signal.windows import dpss

out = Path(__file__).resolve().parent
slope_v_rad = 0.19
with tempfile.TemporaryDirectory() as tmp:
    svg = Path(tmp) / "page3.svg"
    subprocess.run(["pdftocairo", "-f", "3", "-l", "3", "-svg", sys.argv[1], str(svg)], check=True)
    elements = list(ET.parse(svg).getroot().iter())

def vertices(index):
    path = elements[index].get("d")
    return np.array(re.findall(r"[-0-9.]+", path), dtype=float).reshape(-1, 2)

# Map the first and last main-axis ticks: 1 Hz / 10 MHz and −140 / −40 dBc/Hz.
x0, x1 = vertices(562)[0, 0], vertices(625)[0, 0]
y0, y1 = vertices(768)[0, 1], vertices(778)[0, 1]
def convert(xy):
    freq_hz = 10**(7*(xy[:, 0]-x0)/(x1-x0))
    ssb_dbc_hz = -140 + 100*(xy[:, 1]-y0)/(y1-y0)
    # L(f) = S_phi,one-sided(f)/2 in the well-locked, small-phase limit.
    asd_v_rt_hz = slope_v_rad * np.sqrt(2 * 10**(ssb_dbc_hz/10))
    return freq_hz, ssb_dbc_hz, asd_v_rt_hz

fig, ax = plt.subplots(figsize=(9.5, 5.0), layout="constrained")
rows = []
curves = [
    ("main optical lock", [909,910,911,912,908,913,907], "#a84622", 1.5),
    ("secondary path lock", range(914,2572), "#577943", 1.0),
]
for label, indices, color, width in curves:
    # The PDF stores real gaps between frequency ranges. Dashed traces are
    # short independent vector strokes. NaN separators preserve both.
    fx, vx = [], []
    for idx in indices:
        f, L, v = convert(vertices(idx))
        fx.extend([*f, np.nan])
        vx.extend([*v, np.nan])
        rows.extend((label, idx, ff, ll, vv) for ff, ll, vv in zip(f, L, v))
    ax.loglog(fx, vx, color=color, lw=width, label=f"Paper · {label}")
f, L, v = convert(vertices(907))
assert 1.9e6 < f.min() < 2.1e6 and 9.1e6 < f.max() < 9.5e6
with (out/"muller_equivalent_mixer_voltage.csv").open("w") as file:
    writer = csv.writer(file)
    writer.writerow(("trace","vector_segment","offset_hz","ssb_dbc_per_hz","if_v_per_sqrt_hz"))
    writer.writerows(rows)

scope_path = Path(sys.argv[2])
time_s, voltage_v = np.loadtxt(scope_path, usecols=(3,4), delimiter=",", unpack=True)
fs_hz = 1/np.median(np.diff(time_s))
tapers = dpss(len(voltage_v), 2.5, Kmax=4)
psd_v2_hz = 2*np.mean(abs(np.fft.rfft(tapers*(voltage_v-voltage_v.mean())))**2, axis=0)/fs_hz
psd_v2_hz[[0,-1]] *= .5
f = np.fft.rfftfreq(len(time_s), 1/fs_hz)
show = (f>=1e4) & (f<=4.9e6)
ax.loglog(f[show], np.sqrt(psd_v2_hz[show]), color="#237383", lw=1.1,
          label=f"Your measured CH3 · {scope_path.stem}, FALC on")
paper_1mhz_asd = slope_v_rad*np.sqrt(2*10**(-138/10))
ax.scatter(1e6, paper_1mhz_asd, color="#a84622", s=35, zorder=3)
ax.annotate("34 nV/√Hz at 1 MHz", xy=(1e6,paper_1mhz_asd), xytext=(4e4,1.6e-8),
            arrowprops={"arrowstyle":"-", "color":"#a84622"}, fontsize=9, color="#a84622")
ax.set(xlabel="Frequency from the lock point (Hz)",
       ylabel="One-sided IF voltage noise (V/√Hz)",
       title="Müller et al. in volts at your mixer · 0.19 V/rad at quadrature",
       ylim=(1e-8,2e-3), xlim=(1,1.15e7))
ax.legend(frameon=False, fontsize=9, loc="upper left")
ax.grid(alpha=.2)
ax.spines[["top","right"]].set_visible(False)
fig.savefig(out/"paper_at_mixer_voltage.png",dpi=180)
print("1 MHz ASD [nV/√Hz]",paper_1mhz_asd*1e9)
print("Scope voltage quantization [mV]",np.min(np.diff(np.unique(voltage_v)))*1000)
