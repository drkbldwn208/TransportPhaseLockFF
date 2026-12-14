"""Compare the relative optical beat to its own programmed reference for each loop.

All records use 15.36 MS/s. Reuse the October analysis bandwidth and 16.53 ms
windows for fair carrier and noise comparisons. Also evaluate full records.
No phase recentering in frequency, slip excision or alignment between records.
"""
from pathlib import Path
import json
import numpy as np
import pandas as pd
from scipy import signal
import matplotlib.pyplot as plt

out = Path(__file__).resolve().parent
files = Path.home() / 'Downloads/laser_iq_records'
groups = {
    'ADF4108': sorted((out.parent/'10-14-IQ').glob('laser_iq_PLL_shortest_*.npz')),
    'Old RP 9 only': sorted(files.glob('FLI 9 with RP_ch0_D4_20261209*.npz')),
    'Old RP 9/9': sorted(files.glob('FLI 9 FLD 9 with RP_ch0_D4_20261209*.npz')),
    'Old RP 6/7': sorted(files.glob('FLI 6 FLD 7 with RP_ch0_D4_20261209*.npz')),
    'Balanced 7/9': sorted(files.glob('*013324_162018.npz')),
}
assert [len(paths) for paths in groups.values()] == [10, 2, 2, 2, 1]
fs_hz = 15.36e6
block = 262144
trim = 4096
segment = 65536
df_hz = fs_hz / segment
f_hz = np.arange(1, segment//2) * df_hz
f_khz = f_hz / 1e3
# The ADF monitor has an independently identified 3.2 MHz DDC image.
sos = signal.butter(8, 2e6, fs=fs_hz, output='sos')
bands_khz = [(1,10),(10,100),(100,1000),(1,1000),(10,1000),(30,580),
             (30,50),(50,100),(100,205),(165,185),(205,225),(225,300),
             (300,380),(380,580),(520,535),(580,1000),(630,750)]
offsets_khz = [1, 5, 10, 30, 50, 90, 100, 175, 210, 300, 350, 528, 555, 674, 1000]


def db(power):
    return 10*np.log10(power)


def analyze(z):
    mean_power = np.mean(abs(z)**2)
    fraction = abs(z.mean())**2/mean_power
    unit = z/abs(z)
    center = np.angle(unit.mean())
    wrapped = np.angle(unit*np.exp(-1j*center))
    dphi = np.angle(z[1:]*z[:-1].conj())
    turns = (np.angle(z[0])-center + np.r_[0, np.cumsum(dphi)])/(2*np.pi)
    nearest = np.rint(turns)
    # Require a visit within ±0.1 cycle of each new phase center, not a branch-cut crossing.
    events = np.diff(nearest[abs(turns-nearest) < .1])
    duration_s = len(z)/fs_hz
    stats = dict(carrier_pct=100*fraction, wrapped_rad=np.sqrt(np.mean(wrapped**2)),
                 turns_per_ms=abs(events).sum()/(1e3*duration_s),
                 net_iq_hz=(turns[-1]-turns[0])/duration_s,
                 max_step_rad=abs(dphi).max(), min_over_median=abs(z).min()/np.median(abs(z)))
    return stats, dphi


def spectra(z, dphi):
    # A phase winding is real phase motion. Estimate phase PSD via frequency
    # to prevent a step at every window edge. Correct the first difference.
    _, nu_psd = signal.welch(dphi*fs_hz/(2*np.pi), fs_hz, nperseg=segment)
    phi_psd = nu_psd[1:-1]/(f_hz*np.sinc(f_hz/fs_hz))**2
    # Direct RF sidebands per Hz in units of total beat power. Average +f and -f.
    # This includes AM and the nonlinear effect of large phase excursions.
    _, rf = signal.welch(z, fs_hz, nperseg=segment, return_onesided=False)
    sides = (rf[1:segment//2]+rf[-1:segment//2:-1])/(2*np.mean(abs(z)**2))
    return phi_psd, sides


def integrate(psd):
    result = {}
    for a,b in bands_khz:
        mask = (f_khz >= a) & (f_khz < b)
        result[f'rad_{a}_{b}_kHz'] = np.sqrt(psd[mask].sum()*df_hz)
    return result


def load(path):
    with np.load(path) as data:
        assert float(data['sample_rate_hz']) == fs_hz
        if 'metadata_json' in data:
            meta = json.loads(str(data['metadata_json']))
            assert not meta['settings_changed']
            print(path.stem[-22:],meta['reference_alias_hz'],meta['settings_before']['iir'])
        return data['i_adc_counts'].astype(float) + 1j*data['q_adc_counts']


def comparison():
    windows, full_records, summary, spots, curves = [], [], [], [], {}
    for name, paths in groups.items():
        powers, sidebands, fractions, wrapped, rates = [], [], [], [], []
        for path in paths:
            raw = load(path)
            # This one file was flagged in October for deep fading and unresolved phase.
            good = path.name != 'laser_iq_PLL_shortest_1.npz'
            clean = signal.sosfiltfilt(sos,raw)[trim:-trim]
            st, step = analyze(clean)
            info = dict(group=name, file=path.name, used=good)
            full_records.append(dict(**info, duration_s=len(raw)/fs_hz,
                raw_carrier_pct=100*abs(raw.mean())**2/np.mean(abs(raw)**2),
                median_iq_counts=np.median(abs(raw)), raw_min_over_median=abs(raw).min()/np.median(abs(raw)),
                raw_max_step_rad=abs(np.angle(raw[1:]*raw[:-1].conj())).max(),
                carrier_pct=st['carrier_pct'], wrapped_rad=st['wrapped_rad'],
                max_step_rad=st['max_step_rad'], min_over_median=st['min_over_median'],
                turns_per_ms=st['turns_per_ms'] if good else np.nan,
                **(integrate(spectra(clean,step)[0]) if good else {})))
            for start in range(0, len(raw)-block+1, block):
                z = signal.sosfiltfilt(sos,raw[start:start+block])[trim:-trim]
                stats, dphi = analyze(z)
                if not good:
                    continue
                phi, sides = spectra(z,dphi)
                powers.append(phi)
                sidebands.append(sides)
                wrapped.append(stats['wrapped_rad'])
                rates.append(stats['turns_per_ms'])
                fractions.append(stats['carrier_pct'])
                windows.append(dict(**info, start_s=start/fs_hz, **stats, **integrate(phi)))
        phi = np.mean(powers, axis=0)
        cf = np.mean(fractions)
        rf = np.mean(sidebands, axis=0)/(cf/100)
        curves[name] = (phi, rf)
        summary.append(dict(group=name, windows=len(fractions), carrier_pct=cf,
                    min_pct=min(fractions), max_pct=max(fractions),
                    wrapped_rad=np.sqrt(np.mean(np.square(wrapped))),
                    turns_per_ms=np.mean(rates), **integrate(phi)))
        for fk in offsets_khz:
            hw = max(.5, min(.05*fk, 5.0))
            select = abs(f_khz-fk) <= hw
            spots.append(dict(group=name, offset_kHz=fk, half_width_kHz=hw,
                    equivalent_phase_dBc_Hz=db(phi[select].mean()/2),
                    measured_RF_sideband_dBc_Hz=db(rf[select].mean())))
    for stem, rows in [('summary',summary), ('windows',windows), ('full_records',full_records), ('offsets',spots)]:
        pd.DataFrame(rows).to_csv(out/(stem+'.csv'), index=False, float_format='%.8g')
    density = {'offset_Hz':f_hz}
    for name,(phi,rf) in curves.items():
        density[name+' phase_rad2_Hz'] = phi
        density[name+' RF_dBc_Hz'] = db(rf)
    pd.DataFrame(density).to_csv(out/'spectra.csv',index=False,float_format='%.8g')
    print(pd.DataFrame(summary).round(3).to_string(index=False))
    for col in ['equivalent_phase_dBc_Hz','measured_RF_sideband_dBc_Hz']:
        print(col, pd.DataFrame(spots).pivot(index='offset_kHz',columns='group',values=col).round(1))
    return curves, pd.DataFrame(windows), pd.DataFrame(summary).set_index('group')


def draw(curves, windows, summary):
    colors = {'ADF4108':'#596576', 'Old RP 9 only':'#027ca2', 'Old RP 9/9':'#9973b9',
              'Old RP 6/7':'#008264', 'Balanced 7/9':'#cc4615'}
    labels = ['ADF4108', 'Old RP 9 only', 'Old RP 9/9', 'Old RP 6/7', 'Balanced 7/9']
    fig, axes = plt.subplots(2, 2, figsize=(14.6, 8.5), gridspec_kw={'height_ratios':[1.25, 1]})
    fig.subplots_adjust(left=.077, right=.975, top=.82, bottom=.122, hspace=.44, wspace=.21)
    rf_ax, phase_ax, carrier_ax, band_ax = axes.flat
    fig.text(.076,.945,'Optical beat stability at high FALC gain',fontsize=19,weight='bold',color='#152f46')
    fig.text(.076,.902,'Matched 16.53 ms intervals    /    15.36 MS/s    /    RP settings shown as FLI / FLD    /    windings included',
             fontsize=11,color='#4b6174')
    for ax in axes.flat:
        ax.spines[['top','right']].set_visible(False)
        ax.spines[['bottom','left']].set_color('#8090a0')
        ax.tick_params(labelsize=9)
        ax.grid(axis='y',alpha=.2)
        ax.set_axisbelow(True)
    phase_ax.axvspan(205,225, color='#e9c46a',alpha=.3, lw=0)
    phase_ax.axvspan(630,750, color='#e68160',alpha=.12, lw=0)
    bands = [(30,50),(50,100),(100,205),(205,225),(300,380),(380,580),(580,1000)]
    positions = np.arange(len(bands))
    for i, label in enumerate(labels):
        phi, rf = curves[label]
        color = colors[label]
        # Keep comparison curves readable. Old 9/9 is included below and in the CSV files.
        if label != 'Old RP 9/9':
            for ax, power, edges in [(rf_ax, rf, np.geomspace(.8,1000,255)),
                                     (phase_ax, phi, np.arange(100,1001,2))]:
                count = np.histogram(f_khz,edges)[0]
                level = np.histogram(f_khz,edges,weights=power)[0]
                keep = count > 0
                centers = np.sqrt(edges[1:]*edges[:-1])
                ax.plot(centers[keep], db(level[keep]/count[keep]), color=color,
                        label=label, lw=1.8 if label=='Balanced 7/9' else 1.2)
        points = windows[windows.group==label].carrier_pct.to_numpy()
        c = summary.loc[label, 'carrier_pct']
        carrier_ax.scatter(i+np.linspace(-.125,.125,len(points)),points,color=color,alpha=.52,s=15)
        carrier_ax.plot([i-.22,i+.22],[c,c],color=color,lw=3)
        carrier_ax.text(i, max(points)+3, f'{c:.1f}%',ha='center',weight='bold',color=color)
        rms = [summary.loc[label,f'rad_{a}_{b}_kHz'] for a,b in bands]
        band_ax.bar(positions+(i-2)*.16,rms,width=.148,color=color,label=label)
    rf_ax.set(xscale='log',xlim=(.8,1000),ylim=(-87,-31),xlabel='Offset (kHz)',
              ylabel='Sideband density (dBc/Hz)')
    phase_ax.set(xlim=(100,1000),ylim=(-89,-42),xlabel='Offset (kHz)',
                 ylabel='Phase PSD (dB re 1 rad²/Hz)')
    for fk in [528,674]:
        phase_ax.text(fk,-45,f'{fk} kHz',ha='center',fontsize=9,color=colors['Balanced 7/9'])
    carrier_ax.set(ylim=(0,73),xticks=range(5),xticklabels=['ADF4108','Old RP\n9 only','Old RP\n9/9',
                                                            'Old RP\n6/7','Balanced\n7/9'],
                   ylabel='Carrier power (%)')
    band_ax.set(xticks=positions,xticklabels=[f'{a}–{b}' for a,b in bands],ylim=(0,1.04),
                xlabel='Offset band (kHz)',ylabel='Unwrapped phase RMS (rad)')
    for ax, title in zip(axes.flat,['Measured RF sidebands, averaged over both sides',
                                    'Unwrapped phase noise above 100 kHz',
                                    'Coherent fraction at the programmed reference',
                                    'Phase noise integrated in selected bands']):
        ax.set_title(title,loc='left',fontsize=12,weight='bold',color='#152f46',pad=9)
    handles, names = band_ax.get_legend_handles_labels()
    fig.legend(handles,names,loc='upper right',bbox_to_anchor=(.982,.89),frameon=False,ncol=5,fontsize=9)
    fig.text(.076,.025,'Each dot is one interval. The spectra omit old RP 9/9 for clarity. The bars use distinct frequency bands and exclude offsets below 30 kHz.',
             fontsize=10,color='#4b6174')
    fig.savefig(out/'pll_comparison.png',dpi=145)
    fig.savefig(out/'pll_comparison.pdf')


def check_new_record():
    raw = load(groups['Balanced 7/9'][0])
    stats, steps = analyze(raw)
    # Check against the unfiltered I/Q and verify the position of the carrier.
    assert stats['max_step_rad'] < np.pi/2
    power = abs(np.fft.fft(raw)/len(raw))**2/np.mean(abs(raw)**2)
    assert np.argmax(power) == 0 and np.isclose(power.sum(),1)
    phi, _ = spectra(raw, steps)
    print('Full raw record', stats, integrate(phi))
    print('Full 4 Hz bins at +/-1044 Hz, relative to carrier',db(power[[261,-261]]/power[0]))
    periods = []
    for idx, z in enumerate(raw.reshape(25, -1)):
        info, _ = analyze(z)
        periods.append(dict(start_ms=10*idx, **info))
    pd.DataFrame(periods).to_csv(out/'new_10ms.csv',index=False,float_format='%.7g')


if __name__ == '__main__':
    draw(*comparison())
    check_new_record()
