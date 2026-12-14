"""Compare 250 ms RFSoC I/Q records with the same 2 MHz analysis cut and phase-center rule."""

from compare import (
    out,
    files,
    groups,
    load,
    analyze,
    spectra,
    integrate,
    fs_hz,
    f_khz,
    trim,
    sos,
    np,
    pd,
    signal,
    plt,
)
from pathlib import Path
import sys

records = [("Dec 9 · original RP, FLI 9", p) for p in groups["Old RP 9 only"]]
records += [
    ("Balanced, flat", next(files.glob("*014330_644520.npz"))),
    ("Original RP, FLI 9 · 02:01", next(files.glob("*020111_558344.npz"))),
]
for item in sys.argv[1:]:
    records.append((Path(item).stem[-13:], Path(item)))
rows = []
spectra_by_run = {}
window_rows = []
folded = []
for label, path in records:
    raw = load(path)
    z = signal.sosfiltfilt(sos, raw)[trim:-trim]
    stats, dphi = analyze(z)
    psd = spectra(z, dphi)[0]
    spectra_by_run.setdefault(label, []).append(psd)
    # Fit signed FM at the independently identified internal modulation.
    # Average after phase differencing and correct for the short averaging window.
    n = 256
    y = dphi[: len(dphi) // n * n].reshape(-1, n).mean(axis=1) * fs_hz / (2 * np.pi)
    t = (np.arange(len(y)) + 0.5) * n / fs_hz
    drive_hz = 1043.484393
    w = 2 * np.pi * drive_hz * t
    X = np.column_stack([np.ones(len(t)), np.cos(w), np.sin(w)])
    bias, c, s = np.linalg.lstsq(X, y, rcond=None)[0]
    line = np.hypot(c, s) / np.sinc(drive_hz * n / fs_hz)
    # Count completed transitions between neighboring centers in both directions.
    turns = (np.angle(z[0]) - np.angle(np.mean(z / abs(z))) + np.r_[0, np.cumsum(dphi)]) / (2 * np.pi)
    nearest = np.rint(turns)
    core = np.flatnonzero(abs(turns - nearest) < 0.1)
    change = np.diff(nearest[core])
    events = core[1:][change != 0]
    # Fold over a sinusoidal fit to this same trace. This measures association,
    # not causality or the absolute phase of the etalon drive.
    phase_ref = np.arctan2(s, c)
    phase = (events / fs_hz * drive_hz - phase_ref / (2 * np.pi)) % 1
    delta = change[change != 0]
    for sign, parts in [("positive", phase[delta > 0]), ("negative", phase[delta < 0])]:
        folded.append(
            dict(
                label=label,
                file=path.name,
                sign=sign,
                n=len(parts),
                first_harmonic=abs(np.exp(2j * np.pi * parts).mean()),
                in_positive_half_pct=100 * np.mean(np.cos(2 * np.pi * parts) > 0),
            )
        )
    gaps = np.diff(np.r_[0, events, len(z)]) / fs_hz
    a = np.sum(change[change > 0])
    b = -np.sum(change[change < 0])
    rows.append(
        dict(
            label=label,
            file=path.name,
            **stats,
            **integrate(psd),
            fm_peak_Hz=line,
            iq_median_counts=np.median(abs(raw)),
            up_turns=a,
            down_turns=b,
            longest_gap_ms=1000 * gaps.max()
        )
    )
    for k in range(0, len(y) - 600 + 1, 600):
        sec = slice(k * n, (k + 600) * n)
        q, dp = analyze(z[sec])
        window_rows.append(dict(label=label, start_ms=t[k] * 1e3, **q))
df_fold = pd.DataFrame(folded)
df_fold.to_csv(out / "recovery_fold.csv", index=False)
print(df_fold.drop(columns=["file"]).round(2).to_string())
df = pd.DataFrame(rows)
df.to_csv(out / "recovery.csv", index=False, float_format="%.8g")
windows = pd.DataFrame(window_rows)
windows.to_csv(out / "recovery_windows.csv", index=False, float_format="%.8g")
cols = [
    "carrier_pct",
    "turns_per_ms",
    "up_turns",
    "down_turns",
    "net_iq_hz",
    "longest_gap_ms",
    "fm_peak_Hz",
    "rad_10_100_kHz",
    "rad_100_1000_kHz",
    "rad_205_225_kHz",
    "rad_300_380_kHz",
    "rad_630_750_kHz",
    "iq_median_counts",
]
print(df.set_index("label")[cols].round(3).to_string())
print(windows.groupby("label")["carrier_pct"].agg(["min", "median", "max"]))
fig, (ax, bx) = plt.subplots(2, 1, figsize=(10, 6.7), gridspec_kw={"height_ratios": [1.2, 1]})
fig.subplots_adjust(left=0.11, right=0.969, top=0.84, bottom=0.115, hspace=0.42)
fig.text(
    0.11,
    0.939,
    "Beat phase recovery with the original RP filter",
    size=16,
    weight="bold",
    color="#213952",
)
fig.text(
    0.11,
    0.887,
    "250 ms per record   ·   2 MHz analysis bandwidth   ·   full turns retained in phase spectra",
    size=10.5,
)
for color, (name, psd) in zip(
    ["#506387", "#cd692a", "#08786f", "#843989", "#242f39"], spectra_by_run.items()
):
    curve = np.mean(psd, axis=0)
    edges = np.geomspace(0.95, 1000, 430)
    freq = []
    p = []
    for lo, hi in zip(edges, edges[1:]):
        valid = (f_khz >= lo) & (f_khz < hi)
        if valid.any():
            freq.append(f_khz[valid].mean())
            p.append(curve[valid].mean())
    ax.loglog(freq, np.sqrt(p), color=color, lw=1.45, label=name)
    part = windows[windows.label == name].groupby("start_ms").carrier_pct.mean()
    bx.plot(part.index + 5, part.values, color=color, lw=1.7)
ax.set(xlabel="Offset (kHz)", ylabel="Phase ASD (rad/√Hz)", xlim=(0.9, 1000))
ax.axvspan(300, 380, color="#abbac5", alpha=0.24)
ax.legend(frameon=False, ncol=3, fontsize=9, loc="upper right")
bx.set(xlabel="Time (ms)  ·  10 ms windows", ylabel="Carrier fraction (%)", ylim=(0, 60), xlim=(0, 250))
for panel in (ax, bx):
    panel.grid(alpha=0.18)
    panel.spines[["right", "top"]].set_visible(False)
fig.savefig(out / "recovery.png", dpi=148)
