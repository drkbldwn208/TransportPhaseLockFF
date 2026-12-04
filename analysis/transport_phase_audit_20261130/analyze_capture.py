"""Separate capture gaps from periodic phase-extraction error in the 85 MHz record.

The source CSV is unchanged. Assumes the existing transport phase DMA format:
signed scaled-radian codes, pi/512 rad per code; eight samples per 245.76 MHz
fabric clock. A phase-only record cannot measure ADC amplitude or uniquely
identify an I/Q gain error versus a quadrature-angle error.
"""
from pathlib import Path
import hashlib
import json
import os
import tempfile

os.environ.setdefault("MPLCONFIGDIR", tempfile.mkdtemp(prefix="transport_plot_"))
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.optimize import minimize_scalar

source = Path("/home/levlabcukomen/Downloads/85_MHz_mon.csv")
output_dir = Path(__file__).resolve().parent / "capture_85mhz"
output_dir.mkdir(exist_ok=True)
codes = np.loadtxt(source)
assert codes.ndim == 1 and np.all(np.isfinite(codes))
assert np.all(codes == np.rint(codes))
assert np.all((codes >= -512) & (codes <= 511))
sample_rate_hz = 1.96608e9
sample_index = np.arange(codes.size)
phase_rad = codes * np.pi / 512
unwrapped_rad = np.unwrap(phase_rad)

# Fit the uninterrupted portion, not the initial capture-start discontinuity.
steady = sample_index >= 64
phase_slope, phase_intercept = np.polyfit(sample_index[steady], unwrapped_rad[steady], 1)
linear_phase_rad = phase_intercept + phase_slope * sample_index
phase_error_rad = unwrapped_rad - linear_phase_rad
frequency_hz = phase_slope * sample_rate_hz / (2*np.pi)
step_rad = np.angle(np.exp(1j*np.diff(phase_rad)))
step_error_rad = np.angle(np.exp(1j*(step_rad-phase_slope)))
large_jump_indices = np.flatnonzero(np.abs(step_error_rad) > np.deg2rad(15)) + 1

# Repeating distortion: Fourier series in carrier angle. The second harmonic
# is the leading signature of an elliptic I/Q trajectory (gain/angle mismatch).
theta = linear_phase_rad[steady]
fit_matrix = np.column_stack([np.ones(theta.size)] +
                            [fn(k*theta) for k in range(1, 9) for fn in (np.sin, np.cos)])
coefficients = np.linalg.lstsq(fit_matrix, phase_error_rad[steady], rcond=None)[0]


def periodic_error(theta_rad):
    return coefficients[0] + sum(
        coefficients[2*k-1]*np.sin(k*theta_rad) + coefficients[2*k]*np.cos(k*theta_rad)
        for k in range(1, 9))


remaining_error_rad = phase_error_rad[steady] - fit_matrix @ coefficients
harmonic_amplitudes_rad = np.hypot(coefficients[1::2], coefficients[2::2])

# The initial block can be fitted with the same periodic error and a phase
# offset. This is a phase discontinuity, not an estimate of elapsed missing time.
def initial_fit_error(offset_rad):
    initial_theta = linear_phase_rad[:32] + offset_rad
    prediction = initial_theta + periodic_error(initial_theta)
    return np.mean((unwrapped_rad[:32]-prediction)**2)


initial_fit = minimize_scalar(initial_fit_error, bounds=(-4, -2), method="bounded")
initial_offset_rad = float(initial_fit.x)
initial_prediction = linear_phase_rad[:32] + initial_offset_rad
initial_prediction += periodic_error(initial_prediction)

# Pure-gain-mismatch equivalent. This does not distinguish gain from quadrature
# phase error; both generate a second-harmonic ripple in measured phase.
image_ratio = float(harmonic_amplitudes_rad[1])
equivalent_q_over_i = (1-image_ratio)/(1+image_ratio)
equivalent_gain_mismatch_db = -20*np.log10(equivalent_q_over_i)
equivalent_quadrature_error_deg = np.rad2deg(2*np.arctan(image_ratio))

# Fold many cycles; percentiles expose random noise around the smooth response.
folded_phase = (linear_phase_rad[steady]+np.pi) % (2*np.pi) - np.pi
edges = np.linspace(-np.pi, np.pi, 181)
centers = (edges[:-1]+edges[1:])/2
bin_number = np.clip(np.searchsorted(edges, folded_phase, side="right")-1, 0, 179)
percentiles = np.array([np.percentile(phase_error_rad[steady][bin_number == k], [16, 50, 84])
                       for k in range(180)])

plt.rcParams.update({"font.size": 11, "axes.grid": True, "grid.alpha": .22})
fig, axes = plt.subplots(3, 1, figsize=(12, 11), constrained_layout=True)
ax = axes[0]
ax.plot(sample_index[:112], np.rad2deg(phase_rad[:112]), ".-", ms=4, lw=1,
        label="Measured phase")
for boundary in range(0, 113, 8):
    ax.axvline(boundary, color="0.85", lw=.6, zorder=0)
ax.axvline(32, color="C3", ls="--", lw=1.5)
ax.annotate("Only large discontinuity: sample 32\nAfter four 8-sample DMA words",
            xy=(32, np.rad2deg(phase_rad[32])), xytext=(47, -85),
            arrowprops=dict(arrowstyle="->", color="C3"), color="C3", fontsize=10)
ax.set(xlabel="Recorded sample index", ylabel="Wrapped phase [deg]", ylim=(-195, 195),
       title="Start of capture: a sudden offset interrupts the descending ramp")
ax.legend(loc="upper right")

ax = axes[1]
ax.plot(sample_index[1:]/sample_rate_hz*1e6, np.rad2deg(step_error_rad), lw=.4)
ax.scatter(large_jump_indices/sample_rate_hz*1e6,
           np.rad2deg(step_error_rad[large_jump_indices-1]), color="C3", s=28, zorder=3)
ax.annotate("+176.9° relative to expected phase step", xy=(32/sample_rate_hz*1e6, 176.93),
            xytext=(8, 145), arrowprops=dict(arrowstyle="->", color="C3"), color="C3")
ax.set(xlabel="Nominal recorded time [µs; any missing time is unknown]",
       ylabel="Step minus expected step [deg]", ylim=(-18, 190),
       title="Entire 128,000-sample record: no other large jumps")

ax = axes[2]
ax.fill_between(np.rad2deg(centers), np.rad2deg(percentiles[:, 0]),
                np.rad2deg(percentiles[:, 2]), color="C0", alpha=.22, label="16–84% of samples")
ax.plot(np.rad2deg(centers), np.rad2deg(percentiles[:, 1]), color="C0", lw=2,
        label="Measured phase error, median over RF cycles")
second_harmonic = coefficients[3]*np.sin(2*centers)+coefficients[4]*np.cos(2*centers)
ax.plot(np.rad2deg(centers), np.rad2deg(second_harmonic), "k--", lw=1.3,
        label=f"Second harmonic: {np.rad2deg(harmonic_amplitudes_rad[1]):.2f}° peak")
ax.set(xlabel="Fitted carrier phase [deg; arbitrary origin]", ylabel="Phase-extraction error [deg]",
       title="After sample 64: smooth, twice-per-cycle ripple, consistent with I/Q imbalance")
ax.legend(loc="upper right", fontsize=9)
fig.suptitle("85_MHz_mon.csv — capture-start jump and steady quadrature distortion", fontsize=15)
fig.savefig(output_dir / "capture_diagnosis.png", dpi=170)
plt.close(fig)

# A second figure at steady state shows how little the ramp differs from a
# smooth ellipse model; no repeated within-ramp discontinuities are present.
segment = np.arange(1000, 1128)
fig, axes = plt.subplots(2, 1, figsize=(12, 7), constrained_layout=True)
axes[0].plot(segment, np.rad2deg(phase_rad[segment]), ".-", ms=3, label="Measured")
ideal_wrapped = np.angle(np.exp(1j*linear_phase_rad[segment]))
axes[0].plot(segment, np.rad2deg(ideal_wrapped), "k--", lw=1, label="Constant-rate ideal phase")
axes[0].set(xlabel="Recorded sample index", ylabel="Phase [deg]", title="Steady-state sawtooth")
axes[0].legend()
axes[1].plot(segment, np.rad2deg(phase_error_rad[segment]), ".-", ms=3, label="Measured error")
axes[1].plot(segment, np.rad2deg(periodic_error(linear_phase_rad[segment])), "k-", lw=1.5,
             label="Repeating distortion fitted from the whole record")
axes[1].set(xlabel="Recorded sample index", ylabel="Phase error [deg]",
            title="Periodic ripple dominates; residual is 1.12° RMS after an eight-harmonic fit")
axes[1].legend(fontsize=9)
fig.savefig(output_dir / "steady_state_detail.png", dpi=170)
plt.close(fig)

summary = dict(
    source=str(source), source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
    samples=codes.size, sample_rate_assumed_hz=sample_rate_hz,
    nominal_duration_us=codes.size/sample_rate_hz*1e6,
    raw_code_min=int(codes.min()), raw_code_max=int(codes.max()),
    fitted_signed_frequency_hz=float(frequency_hz),
    fit_first_sample=64, large_jump_threshold_deg=15,
    large_jump_indices=large_jump_indices.tolist(),
    large_jump_step_errors_deg=np.rad2deg(step_error_rad[large_jump_indices-1]).tolist(),
    initial_block_relative_offset_deg=float(np.rad2deg(initial_offset_rad)),
    initial_block_periodic_model_residual_rms_deg=float(np.rad2deg(np.sqrt(initial_fit.fun))),
    steady_wrapped_step_min_deg=float(np.rad2deg(step_rad[32:].min())),
    steady_wrapped_step_max_deg=float(np.rad2deg(step_rad[32:].max())),
    steady_phase_error_std_deg=float(np.rad2deg(phase_error_rad[steady].std())),
    steady_phase_error_min_deg=float(np.rad2deg(phase_error_rad[steady].min())),
    steady_phase_error_max_deg=float(np.rad2deg(phase_error_rad[steady].max())),
    harmonic_peak_deg={str(k+1):float(np.rad2deg(v)) for k,v in enumerate(harmonic_amplitudes_rad)},
    periodic_fit_residual_std_deg=float(np.rad2deg(remaining_error_rad.std())),
    explained_phase_error_variance_fraction=float(1-np.var(remaining_error_rad)/np.var(phase_error_rad[steady])),
    pure_gain_imbalance_equivalent_q_over_i=equivalent_q_over_i,
    pure_gain_imbalance_equivalent_db=float(equivalent_gain_mismatch_db),
    pure_quadrature_error_equivalent_deg=float(equivalent_quadrature_error_deg),
    limits=["No ADC amplitude information in this phase-only CSV.",
            "A gap length cannot be uniquely inferred from single-tone phase modulo 2pi.",
            "DMA/FIFO origin of the initial jump is consistent with the data, not proven by it.",
            "Residual RMS includes measurement noise and unmodelled distortion, not necessarily laser phase noise."])
(output_dir / "capture_summary.json").write_text(json.dumps(summary, indent=2)+"\n")
np.savez_compressed(output_dir / "phase_fold.npz", carrier_phase_rad=centers,
                    phase_error_percentiles_rad=percentiles, harmonic_coefficients_rad=coefficients)
assert large_jump_indices.tolist() == [32]
assert abs(abs(frequency_hz)-85e6) < 100
assert np.all(step_rad[32:] < 0)
print(json.dumps(summary, indent=2))
