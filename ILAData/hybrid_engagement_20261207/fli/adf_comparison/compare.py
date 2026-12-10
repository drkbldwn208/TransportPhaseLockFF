"""Compare carrier power at the set reference and unwrapped beat phase noise."""
from pathlib import Path
import csv

import matplotlib.pyplot as plt
import numpy as np
from scipy import signal

out = Path(__file__).resolve().parent
old_dir = out.parents[2] / '10-14-IQ'
common_fs_hz = 15.36e6
window = 262144
trim = 4096
bands_khz = [(1, 10), (10, 100), (100, 1000), (180, 230)]
iq_filter = signal.butter(8, 2e6, fs=common_fs_hz, output='sos')


def load_iq(path):
    with np.load(path) as data:
        z = data['i_adc_counts'].astype(float) + 1j*data['q_adc_counts']
        fs_hz = float(data['sample_rate_hz'])
    if fs_hz != common_fs_hz:
        ratio = int(round(fs_hz/common_fs_hz))
        assert np.isclose(fs_hz/ratio, common_fs_hz)
        z = signal.resample_poly(z, 1, ratio)
    return z


def analyze_window(z, resolved):
    # Remove the old downconversion image at +3.2 MHz before phase extraction.
    z_band = signal.sosfiltfilt(iq_filter, z)[trim:-trim]
    carrier = abs(z_band.mean())**2 / np.mean(abs(z_band)**2)
    unit = z_band/np.abs(z_band)
    center = np.angle(unit.mean())
    wrapped_variance = np.mean(np.angle(unit*np.exp(-1j*center))**2)
    if not resolved:
        return carrier, wrapped_variance, None, None, None
    angle_step = np.angle(z_band[1:] * z_band[:-1].conj())
    inst_hz = common_fs_hz/(2*np.pi) * angle_step
    freq, s_nu = signal.welch(inst_hz, common_fs_hz, nperseg=65536)
    freq = freq[1:]
    s_phi = s_nu[1:] / (freq*np.sinc(freq/common_fs_hz))**2
    phase = np.r_[np.angle(z_band[0]), np.angle(z_band[0])+np.cumsum(angle_step)]
    turns = (phase-center)/(2*np.pi)
    # A completed turn visits the inner 0.1-turn zone around the next center.
    nearest = np.rint(turns)
    core = abs(turns-nearest)<0.1
    completed = np.abs(np.diff(nearest[core])).sum()
    return carrier, wrapped_variance, freq, s_phi, completed


def save_csv(name, rows):
    with (out/name).open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def main():
    old = sorted(old_dir.glob('laser_iq_PLL_shortest_*.npz'))
    assert len(old)==10
    groups = {'ADF4108': old}
    for label, stamp in [('Mixer, X-box 50.6','211835'), ('Mixer, X-box 60.6','212032')]:
        p, = (Path.home()/'Downloads').glob(f'ScopeCaptureMatched*_{stamp}_*.npz')
        groups[label]=[p]
    fig, (ax, bars)=plt.subplots(1,2,figsize=(9.8,4),layout='constrained',
                                 gridspec_kw={'width_ratios':[2.1,1]})
    records, summary = [], []
    for i, (label, paths) in enumerate(groups.items()):
        spectra, fractions, rates, wrapped_variances = [], [], [], []
        for path in paths:
            z = load_iq(path)
            for index in range(len(z)//window):
                keep = path.name != 'laser_iq_PLL_shortest_1.npz'
                frac,wrapped_var,f,p_phi,completed = analyze_window(z[index*window:(index+1)*window],keep)
                rec=dict(label=label,capture=path.name,window_index=index,
                         coherent_fraction=frac,resolved_phase=keep,wrapped_rms_rad=np.sqrt(wrapped_var))
                if keep:
                    spectra.append(p_phi)
                    fractions.append(frac)
                    wrapped_variances.append(wrapped_var)
                    rate = completed / ((window-2*trim)/common_fs_hz*1000)
                    rates.append(rate)
                    rec['complete_turns_per_ms'] = rate
                    for low,high in bands_khz:
                        band=(f>=low*1e3)&(f<high*1e3)
                        rec[f'phase_{low}_{high}_kHz_rms_rad'] = np.sqrt(p_phi[band].sum()*f[0])
                    frequency_hz=f
                records.append(rec)
        psd=np.mean(spectra,axis=0)
        data=dict(label=label,windows=len(spectra),coherent_fraction=np.mean(fractions),
                  min_fraction=min(fractions),max_fraction=max(fractions),
                  complete_turns_per_ms=np.mean(rates),wrapped_rms_rad=np.sqrt(np.mean(wrapped_variances)))
        for low, high in bands_khz:
            band=(frequency_hz>=low*1e3)&(frequency_hz<high*1e3)
            data[f'phase_{low}_{high}_kHz_rms_rad']=np.sqrt(psd[band].sum()*frequency_hz[0])
        summary.append(data)
        # Average density in log-frequency bins for display; integrate native bins above.
        edges=np.geomspace(1000,1e6,175)
        assignment=np.digitize(frequency_hz,edges)-1
        ok=(assignment>=0)&(assignment<len(edges)-1)
        count=np.bincount(assignment[ok],minlength=len(edges)-1)
        total=np.bincount(assignment[ok],weights=psd[ok],minlength=len(edges)-1)
        color=['#323a40','#247693','#ba542a'][i]
        ax.loglog(np.sqrt(edges[:-1]*edges[1:])[count>0],np.sqrt(total[count>0]/count[count>0]),
                  label=label,color=color,lw=1.55)
        bars.scatter(np.full(len(fractions),i)+np.linspace(-.10,.10,len(fractions)),
                     100*np.array(fractions),s=21,color=color,alpha=.6)
        bars.plot([i-.20,i+.20],[100*data['coherent_fraction']]*2,color=color,lw=3)
    ax.set(xlabel='Fourier frequency (Hz)',ylabel='Unwrapped beat phase noise (rad/√Hz)',
           title='All resolved data, including phase windings',xlim=(1000,1e6))
    ax.axvspan(1e3,1e4,color='#bda444',alpha=.09)
    ax.legend(fontsize=8,frameon=False)
    bars.set(ylabel='Coherent carrier power (%)',xticks=[0,1,2],
             xticklabels=['ADF4108','Mixer\n50.6','Mixer\n60.6'],
             title='Matched 16.53 ms intervals',ylim=(10,41))
    for a in (ax,bars):
        a.grid(alpha=.2); a.spines[['right','top']].set_visible(False)
    fig.savefig(out/'adf_vs_mixer.png',dpi=170)
    save_csv('windows.csv',records)
    save_csv('summary.csv',summary)
    for row in summary: print(row)


if __name__ == '__main__':
    main()
