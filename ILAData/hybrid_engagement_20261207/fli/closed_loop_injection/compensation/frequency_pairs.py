"""Check for mirror-frequency correlations in earlier undriven optical records."""
import csv
from pathlib import Path

import numpy as np
from scipy import signal

out = Path(__file__).resolve().parent
runs = [("Off", "224420_239802"), ("Intermediate", "224012_264593"),
        ("High", "224306_632280"), ("Intermediate pre-mod", "233556_076937")]
rows = []
for setting, stamp in runs:
    path, = (Path.home() / "Downloads").glob(f"*{stamp}.npz")
    with np.load(path) as d:
        z = d["i_adc_counts"].astype("complex64")
        z.imag = d["q_adc_counts"]
        fs_hz = float(d["sample_rate_hz"])
    fm_hz = np.angle(z[1:] * z[:-1].conj()) * fs_hz / (2*np.pi)
    rate_hz = fs_hz / 128
    y = signal.resample_poly(fm_hz, 1, 128)[32:-32]
    n = round(rate_hz / 500)  # Nonoverlapping 2 ms windows.
    frames = y[:len(y)//n*n].reshape(-1, n) * signal.windows.hann(n, sym=False)
    spec = np.fft.rfft(frames)
    t_s = np.arange(len(spec))*n/rate_hz
    low_bins = np.arange(20, 96)  # 10–47.5 kHz
    for pair_sum_hz in (94000, 98000, 100000, 102000, 106000):
        high_bins = round(pair_sum_hz / 500) - low_bins
        low, high = spec[:, low_bins], spec[:, high_bins]
        # The phases of mirror frequencies add. The +1.7 Hz drift was
        # estimated independently in the driven tests; apply it to controls too.
        rotation = np.exp(-2j*np.pi*1.7*t_s)[:, None]
        norm = (abs(low)**2).sum(axis=0) * (abs(high)**2).sum(axis=0)
        coherence = abs((rotation * low * high).sum(axis=0))**2 / norm
        rows.append(dict(offload=setting, file=path.name, sum_Hz=pair_sum_hz+1.7,
                         windows=len(frames), median_squared_coherence=np.median(coherence)))
with (out / "undriven_frequency_pairs.csv").open("w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=rows[0])
    writer.writeheader()
    writer.writerows(rows)
