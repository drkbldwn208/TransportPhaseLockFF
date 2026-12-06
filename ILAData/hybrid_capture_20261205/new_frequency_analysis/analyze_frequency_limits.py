"""Scope acquisition limits and old-stage-2 frequency-equivalent illustration.

Input scope CSVs are read only. No absolute frequency reconstruction is attempted:
these SAMPLE records undersample the MHz mixer beat. The detector illustration is
an open-loop algebraic calculation at constant detuning, not a closed-loop model.
"""
import csv
import importlib.util
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

OUT = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('scope_reader', OUT.parent/'analyze_captures.py')
reader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reader)


def rms_ac(values):
    return float(np.std(values)) if len(values) else None


def contiguous_intervals(time_s, selected):
    edges = np.diff(np.r_[False, selected, False].astype(int))
    starts = np.flatnonzero(edges == 1)
    stops = np.flatnonzero(edges == -1)
    dt_s = float(np.median(np.diff(time_s)))
    return [{'start_ms': float(time_s[a]*1e3),
             'stop_ms': float((time_s[b-1]+dt_s)*1e3),
             'duration_ms': float((b-a)*dt_s*1e3),
             'touches_record_edge': bool(a == 0 or b == len(time_s))}
            for a, b in zip(starts, stops)]


rows = []
details = []
for number in range(16, 22):
    time_s, voltage_V, metadata, sources = reader.read_capture(number)
    fs_hz = 1/float(metadata[0]['Sample Interval'])
    mon_V, compensation_V, mixer_V = voltage_V[:, 3], voltage_V[:, 1], voltage_V[:, 2]
    lower_plateau = mon_V <= -4.0
    basis = np.column_stack((np.ones(len(mon_V)), mon_V))
    intercept, slope = np.linalg.lstsq(basis, compensation_V, rcond=None)[0]
    residual = compensation_V-basis@np.array([intercept, slope])
    rows.append(dict(capture=f'ALL{number:04d}', sample_rate_Hz=fs_hz,
                     nyquist_Hz=fs_hz/2, duration_ms=(time_s[-1]-time_s[0])*1e3,
                     points=len(time_s), mon_at_lower_plateau_percent=100*lower_plateau.mean(),
                     mon_at_upper_plateau_percent=100*np.mean(mon_V>=4),
                     compensation_slope_V_per_MON_V=slope,
                     compensation_intercept_V=intercept,
                     compensation_residual_rms_V=np.std(residual),
                     compensation_r_squared=1-np.var(residual)/np.var(compensation_V),
                     mixer_ac_rms_scope_V=rms_ac(mixer_V),
                     mixer_ac_rms_at_lower_MON_plateau_scope_V=rms_ac(mixer_V[lower_plateau]),
                     mixer_ac_rms_away_from_lower_MON_plateau_scope_V=rms_ac(mixer_V[~lower_plateau])))
    details.append(dict(capture=f'ALL{number:04d}', metadata=metadata,
                        sources=sources,
                        mon_excursions_above_minus_3p5_V=contiguous_intervals(time_s, mon_V > -3.5)))

with (OUT/'scope_frequency_limits.csv').open('w', newline='') as handle:
    writer=csv.DictWriter(handle, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
(OUT/'scope_frequency_limits.json').write_text(json.dumps({'metrics':rows,'details':details}, indent=2)+'\n')

# Existing stage 2, gain_shift=0 and capture_gain_shift=6. Frequency-error sign
# is chosen positive; invert reverses the full output without removing ripple.
fabric_hz = 245.76e6
capture_weight = 64
constant_error_hz = 100e3
rail_equivalent_hz = fabric_hz/(2*capture_weight)
t_s = np.linspace(0, 50e-6, 10001)
phase_turns = (constant_error_hz*t_s + .5) % 1 - .5
old_unclipped_hz = constant_error_hz + phase_turns*fabric_hz/capture_weight
old_hz = np.clip(old_unclipped_hz, -rail_equivalent_hz, rail_equivalent_hz)
new_hz = np.full_like(t_s, constant_error_hz)
np.testing.assert_allclose(np.diff(t_s), t_s[1]-t_s[0])
assert np.max(old_hz) == rail_equivalent_hz
assert np.all(new_hz == 100e3)
np.savetxt(OUT/'constant_100kHz_detector_illustration.csv',
           np.column_stack((t_s, phase_turns, old_hz, new_hz)), delimiter=',',
           header='time_s,wrapped_phase_turns,old_stage2_equivalent_error_Hz,new_frequency_only_error_Hz',
           comments='')
plt.rcParams.update({'font.size':11, 'axes.grid':True, 'grid.alpha':.23})
fig, axes = plt.subplots(2, 1, figsize=(11,7.1), sharex=True, layout='constrained')
axes[0].plot(t_s*1e6, old_hz/1e6, color='#cd6b28', label='Old stage 2: phase + frequency', lw=1.5)
axes[0].plot(t_s*1e6, new_hz/1e6, color='#2166ac', label='New frequency-only: same voltage/frequency slope', lw=2)
axes[0].axhline(rail_equivalent_hz/1e6, color='k',ls=':',lw=.8)
axes[0].axhline(-rail_equivalent_hz/1e6, color='k',ls=':',lw=.8)
axes[0].set(ylabel='Output / frequency slope\n(equivalent MHz)', ylim=(-2.2,2.45))
axes[0].legend(loc='upper right', fontsize=9)
axes[0].text(.01,.03,'Constant physical detuning: +100 kHz throughout.\nOld output still sweeps nearly full scale every 10 µs.',
             transform=axes[0].transAxes, fontsize=10,
             bbox=dict(facecolor='white', alpha=.9, edgecolor='none'))
axes[1].plot(t_s*1e6, phase_turns, color='#777777',lw=1.3)
axes[1].set(xlabel='Time (µs)', ylabel='Wrapped phase\n(turns)', ylim=(-.55,.55))
fig.suptitle('Why the old stage-2 voltage is not an instantaneous frequency meter\n'
             'Illustration only: 245.76 MHz processing, phase gain 1, frequency weight 64', fontsize=13)
fig.savefig(OUT/'old_stage2_vs_frequency_only.png',dpi=180)
plt.close(fig)

# Exact alias example: no fitting to data. Frequencies separated by an integer
# sample rate are indistinguishable in regularly sampled real-mixer records.
fs_hz = 100e3
n = np.arange(50)
tsample_s = n/fs_hz
phase0_rad = .37
x_3k = np.cos(2*np.pi*3e3*tsample_s+phase0_rad)
x_2m003 = np.cos(2*np.pi*2.003e6*tsample_s+phase0_rad)
max_alias_error = float(np.max(np.abs(x_3k-x_2m003)))
assert max_alias_error < 1e-10
fig, ax = plt.subplots(figsize=(10,3.8), layout='constrained')
tdense_s = np.linspace(0,tsample_s[-1],3000)
ax.plot(tdense_s*1e3, np.cos(2*np.pi*3e3*tdense_s+phase0_rad), color='#2166ac',lw=1, label='3 kHz continuous signal')
ax.plot(tsample_s*1e3,x_3k,'o',mfc='white',mec='#2166ac',ms=7,label='3 kHz samples')
ax.plot(tsample_s*1e3,x_2m003,'x',color='#cd6b28',ms=6,label='2.003 MHz samples: identical')
ax.set(xlabel='Time (ms)', ylabel='Normalized mixer voltage',
       title='Even ALL0018 at 100 kS/s cannot distinguish 3 kHz from 2.003 MHz')
ax.legend(loc='upper right', fontsize=9)
fig.savefig(OUT/'alias_ambiguity_example.png',dpi=170)
plt.close(fig)

lines=['# Scope frequency limits and detector comparison', '',
'Inputs: ALL0016–ALL0021, read without modification. Channel assignments are CH1 old FPGA stage-2 error, CH2 MON-fed compensation PI, CH3 mixer output, CH4 FALC MON. User reports no intentional setting changes between captures.', '',
'## What the records can establish', '',
'| Capture | Sample rate | Nyquist | Duration | MON ≤ −4 V | Compensation/MON slope |',
'|---|---:|---:|---:|---:|---:|']
for r in rows:
    lines.append(f"| {r['capture']} | {r['sample_rate_Hz']/1e3:g} kS/s | {r['nyquist_Hz']/1e3:g} kHz | {r['duration_ms']:.2f} ms | {r['mon_at_lower_plateau_percent']:.1f}% | {r['compensation_slope_V_per_MON_V']:.3f} V/V |")
lines += ['',
'All records use SAMPLE mode and only 2500 points. A MHz mixer beat is severely undersampled. The scope analog bandwidth limit was OFF, so these are not valid low-pass/anti-aliased samples of the mixer error. A spectrum broader than the analyzer RBW establishes real spectral content and is consistent with frequency modulation, but phase/amplitude modulation can also broaden it. Neither that width nor these CSVs uniquely determines the instantaneous frequency trajectory or its sign.', '',
'Even a clean apparent 3 kHz sinusoid in ALL0018 could be a 2.003 MHz sinusoid: the two give identical samples at 100 kS/s (see alias_ambiguity_example.png). More generally, frequencies n·fs ± f_alias are indistinguishable; a real mixer also loses the sign of rotation. A Hilbert transform here would report an aliased/interpolated phase, not the physical optical beat phase. There is no finite upper bound on detuning from these samples alone.', '',
'FALC MON is near the observed lower plateau in 55–96% of each record. The compensation output approximately follows −0.25×MON plus a small offset; all but the nearly flat ALL0020 have R²=0.927–0.977. This is a descriptive correlation, not a separately measured controller transfer function. It establishes that the compensation branch moves strongly with MON. It does not determine whether the full piezo/EOM polarity is restoring, because their actuator signs are not calibrated.', '',
'For opposite-sign equal-weight summing, the piezo input would be CH1−CH2 ≈ CH1+0.25 MON−offset. Therefore the two controllers can keep pushing the internal piezo integrator while MON is near a rail. Actual summing weights, internal integration, offsets and actuator responses remain uncertain. The plateau is an observed electronic voltage limit, not a measurement of remaining EOM frequency tuning range.', '',
'CH3 has a configured 10× probe factor; its actual physical attenuation is unconfirmed. CH3 RMS values in the CSV are scope-scaled volts and must not be used as a calibrated mixer conversion gain. No lock-duration, MHz excursion, or coherent-fraction claim is inferred from these records.', '',
'## Why old stage 2 is not a frequency-only readout', '',
'At phase gain 1 and frequency weight 64, before polarity inversion and clipping:', '',
'    V / Vpp = wrapped_phase / (2π) + 64·frequency_error_Hz / 245.76e6', '',
'Here Vpp denotes the full DAC voltage span. Dividing this voltage by its frequency slope produces:', '',
'    frequency_equivalent_Hz = frequency_error_Hz + wrapped_phase_turns·3.84e6', '',
'The phase term alone spans ±1.92 MHz in these equivalent units; each wrap produces a 3.84 MHz jump. The example plot holds the actual detuning at exactly +100 kHz while the old output swings almost full scale every 10 µs. The new frequency-only estimate remains at +100 kHz after settling. This is an algebraic detector illustration, not a simulation of the unknown closed-loop laser plant.', '',
'The numerical illustration uses the same frequency-to-voltage slope for both detectors and clips at ±1.92 MHz equivalent. If the measured full span is 5 Vpp, that slope is 1.302 V/MHz (before external scaling/polarity). Do not substitute the earlier nominal 2 Vpp without checking the current chain. The new build allows its slope to be selected separately.', '',
'The new N=1024 frequency estimator has a 4.167 µs measurement aperture. Including aperture and held-output delay, low-frequency effective delay is approximately 4.17 µs plus the existing front end and short pipeline. A truly smooth 1 MHz/s drift therefore introduces only about 4 Hz of lag from this averaging/holding. This does not predict acquisition stability when the controllers themselves drive rapid large excursions.', '',
'## A useful next measurement', '',
'For a physical few-MHz mixer oscillation, capture CH3 at 25–100 MS/s with DC coupling and known attenuation. With this scope’s 2500-point record, 25 MS/s gives only 100 µs of history; use a short record near a MON excursion to resolve individual fringes, and a separate slow record for the millisecond controller evolution. An IQ measurement or independent frequency sign is needed for signed detuning. Triggering on a MON excursion can align the acquisitions statistically but not reconstruct a missing continuous record.', '',
'Once the new frequency-only output is running, calibrate its volts/Hz and capture that output alongside MON/PI. That directly provides a band-limited frequency-error observable; keep the bandwidth within the scope’s sampling limit. Check both no-feedback drift and enabled-controller motion with identical detector slope.', '',
'Files: scope_frequency_limits.csv/json contain measured sampling and controller statistics with original-file SHA256 provenance; old_stage2_vs_frequency_only.png and its CSV contain the explicitly idealized detector comparison; alias_ambiguity_example.png is a mathematical alias example. The script reproduces all new files. Existing mon_compensation_detail.png in the parent folder shows the best-resolved controller excursion.', '',
f'Alias-example numerical identity check: maximum difference = {max_alias_error:.3g}.']
(OUT/'README.md').write_text('\n'.join(lines)+'\n')
print(json.dumps(rows,indent=2))
print('Output:',OUT)
