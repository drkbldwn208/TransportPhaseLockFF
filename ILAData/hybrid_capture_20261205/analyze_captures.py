"""Compare four-channel captures during mixer/FALC laser-lock acquisition.

Voltages retain the scope's probe factors, including CH3's configured 10x.
SAMPLE acquisition at 10--100 kS/s cannot resolve a MHz mixer beat. No phase,
frequency noise, or loop transfer function is inferred from those samples.
Input CSVs and FPGA/Python control sources are not modified.
"""
import csv
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.integrate import cumulative_trapezoid

SOURCE = Path("/media/levlabcukomen/3FB4-E9C2")
OUTPUT = Path(__file__).resolve().parent
LABELS = ["CH1: FPGA stage-2 output", "CH2: compensation PI output",
          "CH3: mixer output (scope-scaled)", "CH4: FALC MON"]
COLORS = ["#d68b00", "#138b9d", "#b33397", "#368d36"]


def read_capture(number):
    traces, metadata, sources = [], [], []
    for channel in range(1, 5):
        path = SOURCE / f"ALL{number:04d}" / f"F{number:04d}CH{channel}.CSV"
        with path.open() as handle:
            rows = list(csv.reader(handle))
        meta = {row[0]: row[1] for row in rows if row[0]}
        data = np.array([[float(row[3]), float(row[4])] for row in rows])
        assert np.isfinite(data).all()
        np.testing.assert_allclose(np.diff(data[:, 0]), float(meta["Sample Interval"]),
                                   rtol=1e-7, atol=1e-12)
        if traces:
            np.testing.assert_allclose(data[:, 0], traces[0][:, 0], atol=1e-12)
        traces.append(data)
        metadata.append(meta)
        sources.append(dict(path=str(path), sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    time_s = traces[0][:, 0]
    voltage_V = np.column_stack([trace[:, 1] for trace in traces])
    return time_s, voltage_V, metadata, sources


def summarize(number, time_s, voltage_V, metadata, sources):
    channels = []
    for index, y in enumerate(voltage_V.T):
        levels = np.unique(y)
        channels.append(dict(channel=index+1, mean_V=float(y.mean()),
                             std_V=float(y.std()), min_V=float(y.min()), max_V=float(y.max()),
                             quantization_step_V=float(np.min(np.diff(levels))),
                             scope_probe_factor=float(metadata[index]["Probe Atten"])))
    mon, pi = voltage_V[:, 3], voltage_V[:, 1]
    # Descriptive relationship at scope resolution, not a plant transfer function.
    basis = np.column_stack([np.ones(len(mon)), mon])
    fit = np.linalg.lstsq(basis, pi, rcond=None)[0]
    residual = pi-basis@fit
    # An integral term is diagnostic only: closed-loop correlation and offsets
    # make it unsuitable for extracting an unknown physical controller reliably.
    integral = cumulative_trapezoid(mon-mon.mean(), time_s, initial=0)
    dynamic_basis = np.column_stack([basis, time_s-time_s.mean(), integral])
    dynamic_fit = np.linalg.lstsq(dynamic_basis, pi, rcond=None)[0]
    settings = (SOURCE/f"ALL{number:04d}"/f"F{number:04d}TEK.SET").read_text()
    return dict(capture=number, samples=len(time_s), dt_s=float(np.median(np.diff(time_s))),
                duration_s=float(time_s[-1]-time_s[0]), channels=channels, sources=sources,
                settings=settings, mon_negative_plateau_fraction=float(np.mean(mon <= -4.0)),
                mon_positive_plateau_fraction=float(np.mean(mon >= 4.0)),
                equal_weight_ch1_minus_ch2_mean_V=float(np.mean(voltage_V[:, 0]-pi)),
                equal_weight_ch1_minus_ch2_at_negative_plateau_mean_V=float(np.mean(
                    (voltage_V[:, 0]-pi)[mon <= -4.0])),
                mon_to_pi_slope_V_per_V=float(fit[1]), pi_intercept_V=float(fit[0]),
                pi_fit_residual_rms_V=float(np.sqrt(np.mean(residual**2))),
                pi_fit_r_squared=float(1-np.var(residual)/np.var(pi)),
                pi_fit_with_integral_residual_rms_V=float(np.sqrt(np.mean(
                    (pi-dynamic_basis@dynamic_fit)**2))))


def main():
    captures = {n: read_capture(n) for n in range(16, 22)}
    summaries = [summarize(n, *captures[n]) for n in captures]
    plt.rcParams.update({"font.size": 10, "axes.grid": True, "grid.alpha": .2})
    for numbers in [(16, 17, 18), (19, 20, 21)]:
        fig, axes = plt.subplots(4, 3, figsize=(15, 10), sharex="col", sharey="row",
                                 layout="constrained")
        for col, n in enumerate(numbers):
            time_s, v, meta, _ = captures[n]
            for row in range(4):
                ax = axes[row, col]
                ax.plot(time_s*1e3, v[:, row], color=COLORS[row], lw=.65)
                ax.axhline(0, color="k", lw=.6, alpha=.3)
                if col == 0:
                    ax.set_ylabel(LABELS[row]+"\nVoltage (V)")
                if row == 0:
                    ax.set_title(f"ALL{n:04d}: {1/float(meta[0]['Sample Interval'])/1e3:g} kS/s")
                if row == 3:
                    ax.set_xlabel("Scope time (ms)")
        fig.suptitle("Hybrid acquisition: slow controller motion and unresolved fast signals\n"
                     "CH3 values include the scope's 10x probe setting; all channels DC coupled",
                     fontsize=14)
        fig.savefig(OUTPUT/f"overview_{numbers[0]}_{numbers[-1]}.png", dpi=170)
        plt.close(fig)

    # ALL0018 was stopped and resolves one broad MON excursion with 10 us steps.
    t, v, _, _ = captures[18]
    s = next(s for s in summaries if s["capture"] == 18)
    fig, axes = plt.subplots(3, 1, figsize=(11, 8), sharex=True, layout="constrained")
    axes[0].plot(t*1e3, v[:, 3], color=COLORS[3], label="CH4 FALC MON")
    axes[0].axhline(-4.2, color="k", ls="--", lw=.8, label="Observed lower plateau: about -4.2 V")
    axes[0].set_ylabel("MON (V)")
    axes[0].legend(loc="upper right")
    axes[1].plot(t*1e3, v[:, 1], color=COLORS[1], label="CH2 compensation PI")
    axes[1].plot(t*1e3, s["pi_intercept_V"]+s["mon_to_pi_slope_V_per_V"]*v[:, 3],
                 color="k", lw=1, alpha=.8, label=f"Fit: {s['pi_intercept_V']:.3f} {s['mon_to_pi_slope_V_per_V']:+.3f} × MON")
    axes[1].set_ylabel("PI output (V)")
    axes[1].legend(loc="upper right")
    axes[2].plot(t*1e3, v[:, 0], '.', ms=2, alpha=.5, color=COLORS[0], label="CH1 samples")
    # Group means describe only the stored samples; aliasing can bias them.
    block = 50
    axes[2].plot(t.reshape(-1, block).mean(1)*1e3,
                 v[:, 0].reshape(-1, block).mean(1), color="k", lw=1.3,
                 label="CH1 mean of each 0.5 ms of stored samples")
    axes[2].set(xlabel="Scope time (ms)", ylabel="FPGA output (V)")
    axes[2].legend(loc="upper right")
    fig.suptitle("ALL0018: compensation PI follows the slow MON excursion with opposite sign\n"
                 "No unique optical phase or detuning can be extracted from these records", fontsize=13)
    fig.savefig(OUTPUT/"mon_compensation_detail.png", dpi=180)
    plt.close(fig)

    fig, axes = plt.subplots(2, 3, figsize=(13, 8), sharex=True, sharey=True, layout="constrained")
    for ax, n, s in zip(axes.flat, captures, summaries):
        _, v, _, _ = captures[n]
        ax.scatter(v[:, 3], v[:, 1], s=5, alpha=.15, color=COLORS[1])
        x = np.array([-4.4, 4.4])
        ax.plot(x, s["pi_intercept_V"]+s["mon_to_pi_slope_V_per_V"]*x, color="k", lw=1)
        ax.set_title(f"ALL{n:04d}: slope {s['mon_to_pi_slope_V_per_V']:.3f}, R²={s['pi_fit_r_squared']:.3f}")
        ax.set(xlabel="FALC MON (V)", ylabel="Compensation PI output (V)")
    fig.suptitle("The measured MON-to-compensation mapping is mostly proportional and inverting")
    fig.savefig(OUTPUT/"mon_pi_correlation.png", dpi=160)
    plt.close(fig)
    result = dict(
        user_topology="CH1 FPGA stage 2 and CH2 MON-fed compensation PI enter the piezo controller with opposite signs.",
        user_settings="No intentional changes recalled between captures; internal piezo integration is suspected, not verified.",
        limitations=["Stored SAMPLE data, not anti-aliased averages: 10--100 kS/s.",
                     "MON plateau is an apparent electronic limit, not a measurement of available EOM tuning range.",
                     "CH3 probe factor is configured as 10; actual connection attenuation has not been confirmed.",
                     "CH1-CH2 assumes equal summing weights and uses stored-sample means; it is not a direct measurement of internal piezo error.",
                     "Captured phase-lock intervals cannot be uniquely identified; a mixer alone does not encode unwrapped phase."],
        captures=summaries)
    (OUTPUT/"metrics.json").write_text(json.dumps(result, indent=2)+"\n")
    for s in summaries:
        print({k:v for k,v in s.items() if k not in ("sources", "settings", "channels")})


if __name__ == "__main__":
    main()
