"""Compare optical beat phase noise, carrier and resolved windings at matched bandwidth."""
import csv
from pathlib import Path
import sys

import matplotlib.pyplot as plt
import numpy as np
from scipy import signal

out = Path(__file__).resolve().parent
sys.path.insert(0, str(out.parent))
import compare as previous

old_paths = sorted(previous.old_dir.glob('laser_iq_PLL_shortest_*.npz'))
new_path, = (Path.home() / 'Downloads').glob('*no mod*024401_956011.npz')
assert len(old_paths) == 10
fs_hz = 7.68e6
bands_khz = [(1, 10), (10, 50), (10, 100), (50, 100), (100, 160),
             (50, 160), (160, 300), (180, 230), (200, 300), (100, 1000)]
rows, summary, densities = [], [], {}
for label, paths in [('ADF4108', old_paths), ('Mixer', [new_path])]:
    spectra = []
    for path in paths:
        with np.load(path) as rec:
            z = rec['i_adc_counts'].astype(float) + 1j * rec['q_adc_counts']
            native_fs = float(rec['sample_rate_hz'])
        # The original D4 recorder averaged 16 fabric clocks. Combining pairs
        # gives the same 32-clock mean and rate as the latest native D5 record.
        ratio = int(round(native_fs/fs_hz))
        assert np.isclose(ratio*fs_hz, native_fs)
        z = z.reshape(-1, ratio).mean(axis=1)
        # Use the historical analyzer with its original filter, trim, and Welch
        # settings. Band-limited interpolation restores its required grid.
        z = signal.resample_poly(z, 2, 1)
        for k in range(len(z)//previous.window):
            section = z[k*previous.window:(k+1)*previous.window]
            resolved = path.name != 'laser_iq_PLL_shortest_1.npz'
            carrier, var, f, psd, turns = previous.analyze_window(section, resolved)
            seconds = (len(section)-2*previous.trim)/previous.common_fs_hz
            row = dict(system=label, file=path.name, section=k, duration_s=seconds,
                       coherent_fraction=carrier, wrapped_variance_rad2=var,
                       phase_resolved=int(resolved), completed_windings=turns)
            if resolved:
                spectra.append(psd)
                for lo, hi in bands_khz:
                    keep = (f>=lo*1e3) & (f<hi*1e3)
                    row[f'rms_{lo}_{hi}_kHz_rad'] = np.sqrt(psd[keep].sum()*f[0])
            rows.append(row)
    all_rows = [r for r in rows if r['system'] == label]
    used = [r for r in all_rows if r['phase_resolved']]
    psd = np.mean(spectra, axis=0)
    densities[label] = psd
    exposure = sum(r['duration_s'] for r in used)
    count = sum(r['completed_windings'] for r in used)
    row = dict(system=label, resolved_intervals=len(used), exposure_s=exposure,
               coherent_fraction_resolved=np.mean([r['coherent_fraction'] for r in used]),
               coherent_fraction_all=np.mean([r['coherent_fraction'] for r in all_rows]),
               wrapped_rms_rad=np.sqrt(np.mean([r['wrapped_variance_rad2'] for r in used])),
               completed_windings=int(count), windings_per_s=count/exposure)
    for lo, hi in bands_khz:
        keep = (f>=lo*1e3) & (f<hi*1e3)
        row[f'rms_{lo}_{hi}_kHz_rad'] = np.sqrt(psd[keep].sum()*f[0])
    summary.append(row)
    print(row)

for name, data in [('summary', summary), ('intervals', rows)]:
    with (out / (name + '.csv')).open('w', newline='') as stream:
        wr = csv.DictWriter(stream, fieldnames=list(data[0]))
        wr.writeheader()
        wr.writerows(data)
np.savetxt(out/'phase_psd.csv', np.column_stack([f, *densities.values()]), delimiter=',',
           header='frequency_Hz,ADF4108_rad2_per_Hz,mixer_024401_rad2_per_Hz', comments='')

fig, (ax, bx) = plt.subplots(1, 2, figsize=(10.6, 4.15), layout='constrained',
                            gridspec_kw={'width_ratios': [2.05, 1]})
for i, (label, p) in enumerate(densities.items()):
    color = ['#525a67', '#007d74'][i]
    edges = np.geomspace(1e3, 1e6, 130)
    bins = np.digitize(f, edges) - 1
    ok = (bins >= 0) & (bins < len(edges)-1)
    n = np.bincount(bins[ok], minlength=len(edges)-1)
    power = np.bincount(bins[ok], weights=p[ok], minlength=len(n))
    center = np.sqrt(edges[:-1] * edges[1:])
    ax.semilogx(center[n>0], 10*np.log10(power[n>0]/n[n>0]), color=color, lw=1.8,
                label=['October ADF4108', 'Latest mixer lock, drive off'][i])
    values = [100*r['coherent_fraction'] for r in rows if r['system']==label and r['phase_resolved']]
    bx.scatter(i + np.linspace(-.09,.09,len(values)), values, s=27, color=color, alpha=.70)
    bx.plot([i-.17,i+.17], [np.mean(values)]*2, color=color, lw=3)
    bx.text(i, max(values)+2.5, f'{np.mean(values):.1f}% mean',
            ha='center', color=color, fontsize=10)
ax.set(xlabel='Fourier frequency (Hz)', ylabel='Phase PSD (dB re 1 rad²/Hz)',
       title='Residual beat phase, including windings', xlim=(1e3, 1e6))
ax.axvspan(50e3, 100e3, color='#e3b44b', alpha=.14)
ax.legend(loc='lower left', frameon=False, fontsize=9)
bx.set(xticks=[0,1], xticklabels=['ADF4108','Mixer'], xlim=(-.45,1.45), ylim=(0,65),
       ylabel='Coherent carrier power (%)', title='Matched 16.53 ms intervals')
for a in (ax, bx):
    a.grid(axis='y', alpha=.2)
    a.spines[['right','top']].set_visible(False)
fig.savefig(out/'adf_vs_mixer_024401.png', dpi=175)
