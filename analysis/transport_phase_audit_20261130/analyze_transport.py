"""Transport PLL phase-distortion fingerprints; no hardware/project modifications.

Run with Python containing NumPy/Matplotlib and a host g++ compiler. Uses the
AMD bit-accurate C model packaged with the existing cordic_arctan IP. Its
out-of-spec predictions are diagnostic examples, not vendor guarantees.
"""
from pathlib import Path
import ctypes
import json
import subprocess
import tempfile
import zipfile

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

output_dir = Path(__file__).resolve().parent
project_dir = output_dir.parents[1]
archive = project_dir / "TransportPhaseLockFF.gen/sources_1/ip/cordic_arctan/cmodel/cordic_v6_0_bitacc_cmodel_lin64.zip"
model_dir = Path(tempfile.mkdtemp(prefix="transport_cordic_audit_"))
with zipfile.ZipFile(archive) as model_zip:
    model_zip.extractall(model_dir)
subprocess.run([
    "g++", "-O2", "-shared", "-fPIC", str(output_dir / "cordic_model.cpp"),
    f"-I{model_dir}", f"-L{model_dir}", "-lIp_cordic_v6_0_bitacc_cmodel",
    f"-Wl,-rpath,{model_dir}", "-o", str(model_dir / "transport_model.so"),
], check=True)
# Loading GMP explicitly also resolves the vendor library's transitive dependency.
ctypes.CDLL(str(model_dir / "libgmp.so.11"), mode=ctypes.RTLD_GLOBAL)
model = ctypes.CDLL(str(model_dir / "transport_model.so"))
array_pointer = np.ctypeslib.ndpointer(dtype=np.float64, flags="C_CONTIGUOUS")
model.transport_atan.argtypes = [array_pointer, array_pointer, array_pointer, ctypes.c_size_t]
model.transport_atan.restype = ctypes.c_int


def phase_model(i_codes, q_codes):
    """Actual transport CORDIC settings; return radians from raw integer codes."""
    i_codes = np.ascontiguousarray(i_codes, dtype=np.float64)
    q_codes = np.ascontiguousarray(q_codes, dtype=np.float64)
    assert i_codes.shape == q_codes.shape
    assert max(np.max(np.abs(i_codes)), np.max(np.abs(q_codes))) <= 32768
    phase_codes = np.zeros_like(i_codes)
    status = model.transport_atan(i_codes, q_codes, phase_codes, i_codes.size)
    assert status == 0, f"AMD model returned {status}"
    return phase_codes * np.pi / 512


def wrap(phase_rad):
    return np.angle(np.exp(1j * phase_rad))


def adc_codes(signal_fs):
    # Gen-3 ADC: 14 bits, MSB-aligned in the 16-bit stream. No DSP gain assumed.
    return np.clip(np.rint(signal_fs * 8192), -8192, 8191) * 4


def tone_phase(amplitude_fs, theta_rad):
    return phase_model(adc_codes(amplitude_fs * np.cos(theta_rad)),
                       adc_codes(amplitude_fs * np.sin(theta_rad)))


theta_rad = np.linspace(-np.pi, np.pi, 8192, endpoint=False)
amplitudes_fs = np.unique(np.r_[np.linspace(.1, .999, 181), np.arange(.855, .862, .0001)])
max_error_rad = []
rms_error_rad = []
for amplitude_fs in amplitudes_fs:
    error_rad = wrap(tone_phase(amplitude_fs, theta_rad) - theta_rad)
    max_error_rad.append(np.max(np.abs(error_rad)))
    rms_error_rad.append(np.std(error_rad))
max_error_rad = np.asarray(max_error_rad)
rms_error_rad = np.asarray(rms_error_rad)
# A one-degree error threshold separates arithmetic overload from ~one-LSB errors.
onset_fs = float(amplitudes_fs[np.flatnonzero(max_error_rad > np.deg2rad(1))[0]])
onset_dbfs = 20 * np.log10(onset_fs)
adc_full_scale_vpp = 1.0  # DS926 v1.14, ZU4xDR table, nominal at DSA=0 dB.
adc_input_ohm = 100.0
full_scale_dbm = 10 * np.log10(adc_full_scale_vpp**2 / (8 * adc_input_ohm) / .001)

# Axis sanity check; a one-code negative bias is expected with truncation.
axis_phase = phase_model(np.array([8192, 0, -8192, 0]), np.array([0, 8192, 0, -8192]))
assert np.max(np.abs(wrap(axis_phase - np.array([0, np.pi/2, np.pi, -np.pi/2])))) < .01
assert np.max(max_error_rad[amplitudes_fs <= .5]) < .01
assert .85 < onset_fs < .87

plt.rcParams.update({"font.size": 11, "axes.grid": True, "grid.alpha": .25})
fig, axes = plt.subplots(2, 2, figsize=(14, 9), constrained_layout=True)
phase_cycles = np.linspace(-.5, 1.5, 4096, endpoint=False)
wave_phase = 2 * np.pi * phase_cycles
axes[0, 0].plot(phase_cycles, np.rad2deg(wrap(wave_phase)), "k--", lw=1.2, label="Ideal sawtooth")
axes[0, 0].plot(phase_cycles, np.rad2deg(tone_phase(.9, wave_phase)), color="C3", lw=1.5,
                label="AMD model: 90% of ADC full scale")
axes[0, 0].set(xlabel="RF cycles (one cycle = 11.765 ns at 85 MHz)",
                ylabel="Extracted phase [deg]", title="CORDIC overload: steps / plateaus within each ramp")
axes[0, 0].legend(fontsize=9)

for amplitude_fs in [.5, .87, .9, .99]:
    error = wrap(tone_phase(amplitude_fs, theta_rad) - theta_rad)
    axes[0, 1].plot(np.rad2deg(theta_rad), np.rad2deg(error), lw=1,
                    label=f"{amplitude_fs:.0%} ADC FS ({20*np.log10(amplitude_fs):.2f} dBFS)")
axes[0, 1].set(xlabel="True I/Q angle [deg]", ylabel="Phase error [deg]",
                title="Overload repeats at the same RF phase")
axes[0, 1].legend(fontsize=9)

# These two comparisons deliberately use floating-point atan2 to isolate analog
# distortion from the independent fixed-point CORDIC failure above.
clipped_i = np.clip(1.25*np.cos(theta_rad), -1, 1)
clipped_q = np.clip(1.25*np.sin(theta_rad), -1, 1)
clipped_phase = np.arctan2(clipped_q, clipped_i)
imbalanced_phase = np.arctan2(.8*np.sin(theta_rad), np.cos(theta_rad))
axes[1, 0].plot(np.rad2deg(theta_rad), np.rad2deg(wrap(clipped_phase-theta_rad)),
                label="ADC hard clipping: 125% nominal amplitude")
axes[1, 0].plot(np.rad2deg(theta_rad), np.rad2deg(wrap(imbalanced_phase-theta_rad)),
                label="Q amplitude 20% smaller than I")
axes[1, 0].set(xlabel="True I/Q angle [deg]", ylabel="Phase error [deg]",
                title="ADC clipping / coupler imbalance: mostly smooth bending")
axes[1, 0].legend(fontsize=9)

axes[1, 1].plot(amplitudes_fs*100, np.rad2deg(max_error_rad), lw=1.8)
axes[1, 1].axvline(50, color="C2", ls="--", label="Documented ±1 component limit")
axes[1, 1].axvline(onset_fs*100, color="C3", ls=":", label=f"Model onset ≈ {onset_fs:.1%} FS")
axes[1, 1].set(xlabel="Peak amplitude of EACH I/Q ADC channel [% of full scale]",
                ylabel="Maximum phase error [deg]", title="Numerical overload begins before ADC clipping")
axes[1, 1].legend(fontsize=9)
fig.suptitle("Transport 2:1 PLL — existing 16→12-bit AMD CORDIC, no input scaling", fontsize=15)
fig.savefig(output_dir / "cordic_overload.png", dpi=170)
plt.close(fig)

# Capture fingerprint: continuous converter / non-stallable CORDIC loses one
# 8-sample word while the DMA is not ready. This is illustrative, not a measured
# TREADY trace or a full RTL/DDR simulation. Actual gap lengths are unknown.
sample_rate_hz = 1.96608e9
sample_index = np.arange(112)
gap_start = 40
actual_index = sample_index + 8*(sample_index >= gap_start)
fig, axes = plt.subplots(2, 1, figsize=(12, 7), constrained_layout=True)
for ax, frequency_hz in zip(axes, [85e6, 170e6]):
    theta = 2*np.pi*frequency_hz*sample_index/sample_rate_hz - 2
    theta_with_gap = 2*np.pi*frequency_hz*actual_index/sample_rate_hz - 2
    phase = tone_phase(.4, theta_with_gap)
    ax.plot(sample_index, np.rad2deg(wrap(theta)), "k--", lw=1, label="Contiguous samples")
    ax.plot(sample_index, np.rad2deg(phase), ".-", ms=3, lw=1, label="One missing 8-sample word")
    ax.axvline(gap_start, color="C3", ls=":")
    delta_deg = np.rad2deg(wrap(2*np.pi*frequency_hz*8/sample_rate_hz))
    ax.set(xlabel="Recorded sample index (gaps are not timestamped)", ylabel="Phase [deg]",
            title=f"{frequency_hz/1e6:g} MHz: apparent phase step {delta_deg:+.2f}° after one missing word")
    ax.legend(loc="upper right", fontsize=9)
fig.suptitle("A sporadic DMA gap can interrupt an otherwise clean sawtooth", fontsize=15)
fig.savefig(output_dir / "dma_gap_fingerprint.png", dpi=170)
plt.close(fig)

rows = []
for amplitude_fs in [.5, .8, .86, .87, .9, .99]:
    error = wrap(tone_phase(amplitude_fs, theta_rad)-theta_rad)
    rows.append(dict(amplitude_fs=amplitude_fs, peak_codes=amplitude_fs*32768,
                     dbfs=20*np.log10(amplitude_fs),
                     max_error_deg=float(np.rad2deg(abs(error).max())),
                     error_std_deg=float(np.rad2deg(error.std()))))
summary = dict(
    model="AMD CORDIC v6.0 bit-accurate C model from generated cordic_arctan IP",
    input_width=16, output_width=12, input_fraction_bits=14, phase_lsb_rad=np.pi/512,
    coarse_rotation=True, rounding="truncate", input_adc_quantization_bits=14,
    model_onset_definition="first amplitude with maximum angular error >1 degree",
    model_onset_adc_fraction=onset_fs, model_onset_dbfs=onset_dbfs,
    model_onset_peak_codes=onset_fs*32768,
    adc_full_scale_vpp=adc_full_scale_vpp, differential_termination_ohm=adc_input_ohm,
    adc_full_scale_dbm=full_scale_dbm, model_onset_at_adc_dbm=full_scale_dbm+onset_dbfs,
    documented_component_limit_at_adc_dbm=full_scale_dbm+20*np.log10(.5),
    adc_dsa_db=0, rf_chain_loss_db="not included / not measured", examples=rows,
)
(output_dir / "results.json").write_text(json.dumps(summary, indent=2)+"\n")
np.savez_compressed(output_dir / "model_sweep.npz", amplitude_fs=amplitudes_fs,
                    max_error_rad=max_error_rad, error_std_rad=rms_error_rad)
print(json.dumps(summary, indent=2))
