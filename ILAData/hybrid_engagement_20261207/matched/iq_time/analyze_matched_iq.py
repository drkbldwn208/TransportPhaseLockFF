"""Measure phase winding, dwell times, signed frequency and signal quality.

The ADC DDC subtracts the programmed signed NCO phase. For the 1.16608 GHz
physical image and −800 MHz programmed alias, increasing physical beat
frequency gives increasing phase of I+jQ. The analog mixer LO is separate.
No fitted or mean frequency is removed. No phase synchronization to Tek is assumed.
"""
from collections import deque
from pathlib import Path
import csv
import json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from scipy.signal import welch

source = Path.home() / 'Downloads/ScopeCaptureMatchedSettings_ch0_D2_20261207_202558_104297.npz'
output = Path(__file__).resolve().parent


def longest_dwell(lows, highs, limit_turns):
    """Longest contiguous sequence of 16-sample blocks spanning less than limit."""
    low_indices, high_indices = deque(), deque()
    start = 0
    best = (0, 0)
    for end in range(len(lows)):
        while low_indices and lows[low_indices[-1]] >= lows[end]:
            low_indices.pop()
        while high_indices and highs[high_indices[-1]] <= highs[end]:
            high_indices.pop()
        low_indices.append(end)
        high_indices.append(end)
        while low_indices and high_indices and highs[high_indices[0]] - lows[low_indices[0]] >= limit_turns:
            if low_indices[0] == start:
                low_indices.popleft()
            if high_indices[0] == start:
                high_indices.popleft()
            start += 1
        if end+1-start > best[1]-best[0]:
            best = (start, end+1)
    return best


def transitions(phase_turns, center_turns, tolerance):
    """Require entering an adjacent phase-equivalent region to confirm a turn."""
    relative = phase_turns - center_turns
    levels = np.rint(relative).astype(np.int32)
    visited = np.flatnonzero(abs(relative-levels) <= tolerance)
    changes = np.flatnonzero(np.diff(levels[visited]))
    reached = visited[changes+1]
    return reached, levels[reached]-levels[visited[changes]]


def write_table(name, rows):
    with (output / name).open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


with np.load(source) as d:
    fs_hz = float(d['sample_rate_hz'])
    metadata = json.loads(str(d['metadata_json']))
    iq = d['i_adc_counts'] + 1j*d['q_adc_counts']
assert not (metadata['monitor_status'] & 0b1100) and not metadata['settings_changed']
amplitude_counts = abs(iq)
increment_rad = np.angle(iq[1:]*iq[:-1].conj())
assert np.max(abs(increment_rad)) < np.pi/2 and np.min(amplitude_counts) > 0
phase_turns = np.r_[0., np.cumsum(increment_rad, dtype='f8')/(2*np.pi)]
duration_s = (len(iq)-1)/fs_hz
unit_mean = np.mean(iq/amplitude_counts, dtype='complex128')
center_turns = (np.angle(unit_mean)-np.angle(iq[0]))/(2*np.pi)
event_idx, direction = transitions(phase_turns, center_turns, 0.1)
assert np.all(abs(direction)==1)

stats = []
for nominal_us in [.25, .5, 1, 2, 5, 10, 20, 50, 100, 1000]:
    n = round(nominal_us*1e-6*fs_hz)
    # Frequency uses the full endpoint difference over n intervals.
    # Range uses n samples of each nonoverlapping block, i.e. (n−1) intervals.
    change = np.diff(phase_turns[::n])
    frequency_khz = change*fs_hz/n/1000
    blocks = phase_turns[:(len(iq)//n)*n].reshape(-1, n)
    span = np.ptp(blocks,axis=1)
    p05,p50,p95 = np.percentile(frequency_khz,[5,50,95])
    large = abs(change[:-1]) > np.median(abs(change))
    stats.append(dict(request_us=nominal_us, actual_us=n*1e6/fs_hz, blocks=len(span),
        detuning_p05_kHz=p05, detuning_p50_kHz=p50, detuning_p95_kHz=p95,
        detuning_rms_including_mean_kHz=np.sqrt(np.mean(frequency_khz**2)),
        adjacent_frequency_correlation=np.corrcoef(change[:-1],change[1:])[0,1],
        next_window_same_sign_given_above_median_magnitude=np.mean(np.sign(change[:-1][large])==np.sign(change[1:][large])),
        fraction_positive=np.mean(change>0), fraction_net_ge_1_turn=np.mean(abs(change)>=1),
        median_phase_span_turns=np.median(span), fraction_span_lt_quarter=np.mean(span<.25),
        fraction_span_lt_half=np.mean(span<.5), fraction_span_lt_one=np.mean(span<1)))
write_table('iq_window_statistics.csv',stats)

granularity = 16
blocks = phase_turns[:len(iq)//granularity*granularity].reshape(-1, granularity)
low, high = blocks.min(axis=1), blocks.max(axis=1)
dwells = []
for limit in [.1,.25,.5,1.]:
    start,stop = longest_dwell(low, high, limit)
    a,b = start*granularity,stop*granularity
    dwells.append(dict(limit_turns=limit, start_ms=a/fs_hz*1e3, end_ms=(b-1)/fs_hz*1e3,
        duration_lower_bound_us=(b-a-1)/fs_hz*1e6,
        maximum_additional_us=(2*granularity-2)/fs_hz*1e6,
        phase_span_turns=np.ptp(phase_turns[a:b]), phase_rms_about_mean_rad=np.std(phase_turns[a:b])*2*np.pi))
write_table('iq_longest_contiguous_dwells.csv',dwells)
threshold_results = []
for tolerance in [.05,.1,.15,.2,.25]:
    ii,ss = transitions(phase_turns, center_turns, tolerance)
    threshold_results.append(dict(tolerance_turns=tolerance,positive=int(sum(ss>0)),
        negative=int(sum(ss<0)),median_interval_us=np.median(np.diff(ii))/fs_hz*1e6,
        max_interval_us=max(np.diff(ii))/fs_hz*1e6, median_event_amplitude_counts=np.median(amplitude_counts[ii])))
write_table('iq_winding_threshold_check.csv',threshold_results)

f_hz, increment_psd = welch(increment_rad,fs=fs_hz,nperseg=4096)
hf = (f_hz>=10e6) & (f_hz<=25e6)
phase_psd = increment_psd[hf]/(4*np.sin(np.pi*f_hz[hf]/fs_hz)**2)
hf_phase_rms = np.sqrt(np.trapz(phase_psd,f_hz[hf]))
summary = dict(file=source.name, channel=metadata['adc'], sample_rate_Hz=fs_hz,
    geometry='Signed beat minus programmed reference for expected RF image. Analog LO is unrecorded.',
    n_samples=len(iq),duration_s=duration_s,nco_alias_Hz=metadata['reference_alias_hz'],
    settings_changed=metadata['settings_changed'], net_turns=phase_turns[-1],
    whole_record_phase_span_turns=np.ptp(phase_turns),mean_detuning_Hz=phase_turns[-1]/duration_s,
    max_raw_sample_increment_rad=float(max(abs(increment_rad))),
    minimum_amplitude_counts=float(amplitude_counts.min()),
    amplitude_counts_p01_p05_p50_p95_p99=np.percentile(amplitude_counts,[1,5,50,95,99]).tolist(),
    event_amplitude_counts_p01_p05_p50_p95_p99=np.percentile(amplitude_counts[event_idx],[1,5,50,95,99]).tolist(),
    resultant_length=abs(unit_mean),preferred_angle_rad=np.angle(unit_mean),
    fraction_at_exact_DDC_frequency=abs(np.mean(iq,dtype='complex128'))**2/np.mean(amplitude_counts**2),
    measured_phase_rms_10_to_25MHz_rad=float(hf_phase_rms),
    receiver_floor_note='Total measured phase in the band; electronics-only noise requires an independent calibration.')
(output/'iq_summary.json').write_text(json.dumps(summary, indent=2)+'\n')

# Show the entire trajectory, one exceptional dwell, and its escape with all
# shots referenced to the same programmed frequency. Vertical offsets in the
# zooms are constants only.
fig = plt.figure(figsize=(10.7,7.0),layout='constrained')
gs = fig.add_gridspec(3,2,height_ratios=[.9,1.15,.85])
aw = fig.add_subplot(gs[0,:])
az = fig.add_subplot(gs[1,0])
ae = fig.add_subplot(gs[1,1])
af = fig.add_subplot(gs[2,0],sharex=ae)
aa = fig.add_subplot(gs[2,1],sharex=ae)
ds = 512
time_ms = np.arange(0,len(iq),ds)/fs_hz*1e3
aw.plot(time_ms,phase_turns[::ds],lw=.8,color='#195c86')
aw.set(ylabel='Phase (turns)',xlabel='Time from start of I/Q record (ms)',title='Full record referenced to the programmed NCO')
gap = np.argmax(np.diff(event_idx))
gap_a, gap_b = event_idx[gap:gap+2]
dwell = dwells[-1]
a = max(0,gap_a-round(60e-6*fs_hz))
b = min(len(iq),gap_b+round(100e-6*fs_hz))
ref = round(np.median(phase_turns[gap_a:gap_b])-center_turns)+center_turns
select = np.arange(a,b,12)
az.plot((select-gap_b)/fs_hz*1e6,phase_turns[select]-ref,lw=.8,color='#195c86')
az.axvspan((dwell['start_ms']*.001-gap_b/fs_hz)*1e6,(dwell['end_ms']*.001-gap_b/fs_hz)*1e6,color='#dfebef',zorder=-1)
az.set(ylabel='Phase (turns)',xlabel='Time relative to next winding event (µs)',title='Longest dwell within a one-turn interval')
az.axvline(0,lw=1,color='#9c4b14',ls=':')
aw.axvspan(a/fs_hz*1e3,b/fs_hz*1e3,color='#9c4b14',alpha=.35)
a = gap_b-round(30e-6*fs_hz)
b = gap_b+round(60e-6*fs_hz)
j = np.arange(a,b)
te = (j-gap_b)/fs_hz*1e6
ae.plot(te,phase_turns[a:b]-ref,lw=.9,color='#195c86')
ae.set(ylabel='Phase (turns)',xlabel='Time relative to winding event (µs)',title='Phase at escape')
n = round(1e-6*fs_hz)
f = np.diff(phase_turns[a:b:n])*fs_hz/n/1000
af.plot(te[::n][:-1]+n*0.5e6/fs_hz,f,lw=1,color='#813c1d')
af.set(ylabel='Beat − reference (kHz)',xlabel='Time relative to winding event (µs)',title='1 µs mean detuning')
aa.plot(te,amplitude_counts[a:b],color='#6c797d',lw=.5)
aa.set(ylabel='I/Q magnitude (ADC counts)',xlabel='Time relative to winding event (µs)',title='Beat amplitude through the escape',ylim=(0,1100))
for ax in [ae,af,aa]:
    ax.axvline(0,lw=1,color='#9c4b14',ls=':')
for ax in [aw,az,ae,af,aa]:
    ax.grid(alpha=.18)
fig.savefig(output/'iq_signed_phase_and_escape.png',dpi=170)
print(json.dumps(summary,indent=2))
