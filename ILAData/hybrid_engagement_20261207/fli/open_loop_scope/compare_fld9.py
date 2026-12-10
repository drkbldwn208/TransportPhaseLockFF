"""Compare the electrical and optical response with and without FALC FLD 9.

CH2 is the injected sine, CH3 the optical mixer IF (beat above LO), and CH4
the FALC monitor. Use confirmed settings for 38–59 and flag witness 37.
"""
import csv
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from fit_scope import fit_record

output = Path(__file__).resolve().parent / 'differentiator_comparison'
usb = Path('/media/levlabcukomen/USB321FD')
groups = [(range(29, 37), 'FLI 9, original IF load'),
          ([37], 'High gain witness'),
          (range(38, 46), 'FLI 9'),
          ([46], 'FLI + FLD, before matching'),
          (range(47, 60), 'FLI + FLD, matched')]


def as_phasors(rows, key):
    return np.array([r[key]*np.exp(1j*np.deg2rad(r[key+'_phase_deg'])) for r in rows])


def write_csv(filename, rows):
    with (output/filename).open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def plant(rows):
    # Fit optical frequency = K * MON. Equal Hz/V sensitivity per record would
    # underweight the large-drive measurements; ordinary phasor least squares
    # weights each response ratio by the squared voltage at the driven tone.
    voltage = np.array([r['monitor_v_peak'] for r in rows])
    gain = as_phasors(rows, 'optical_frequency_per_mon_hz_v') / 1e6
    fit = np.average(gain, weights=voltage**2)
    return fit


def output_group(rows):
    electric = as_phasors(rows, 'mon_per_drive_v_v')
    optical = as_phasors(rows, 'optical_per_drive_rad_v')
    k = plant(rows)
    return dict(setting=rows[0]['setting'], frequency_khz=rows[0]['freq_khz'],
                records=' '.join(r['record'][-2:] for r in rows), repeats=len(rows),
                drive_mv_pk=np.mean([r['drive_v_peak']*1000 for r in rows]),
                monitor_mv_pk=np.mean([r['monitor_v_peak']*1000 for r in rows]),
                monitor_drive_v_v=abs(electric.mean()),
                electrical_phase_rel_inversion_deg=np.angle(-electric.mean(),deg=True),
                optical_rad_per_drive_v=abs(optical.mean()),
                optical_drive_deg=np.angle(optical.mean(),deg=True),
                optical_complex_sem_rad_per_drive_v=(optical.std(ddof=1)/np.sqrt(len(rows)) if len(rows)>1 else ''),
                optical_freq_per_monitor_MHz_v=abs(k),optical_freq_monitor_deg=np.angle(k,deg=True),
                if_envelope_v_pk=np.mean([r['if_median_v_peak'] for r in rows]))


def plot(rows, fits):
    fig, axs = plt.subplots(1, 3, figsize=(12.6, 4.05), layout='constrained')
    colors = {'FLI 9, original IF load':'#588294','FLI 9':'#19667c',
              'FLI + FLD, matched':'#bd5228','FLI + FLD, before matching':'#735ca1',
              'High gain witness':'#735ca1'}
    for group in ('FLI 9, original IF load', 'FLI 9', 'FLI + FLD, matched'):
        data = sorted([r for r in fits if r['setting']==group],key=lambda r:r['frequency_khz'])
        x = [r['frequency_khz'] for r in data]
        # Baseline 400/410 kHz are separate observations. Keep lines as guides only.
        for ax,key in zip(axs[:2], ['monitor_drive_v_v','electrical_phase_rel_inversion_deg']):
            ax.plot(x,[r[key] for r in data],'o' if len(x)==1 else 'o--',
                    label=group,color=colors[group],lw=1.2,ms=5)
    axs[0].set(ylabel='MON / injected voltage (V/V)', title='Electrical gain')
    axs[1].set(ylabel='Phase relative to inversion (deg)', title='Electrical phase')
    for ax in axs[:2]:
        ax.set_xlabel('Drive frequency (kHz)')
    axs[0].legend(frameon=False,fontsize=8)
    ax=axs[2]
    for freq,color in [(275,'#266f85'),(500,'#ba562e')]:
        subset=[r for r in rows if r['freq_khz']==freq and int(r['record'][-2:])>=37]
        z=as_phasors(subset,'optical_frequency_per_mon_hz_v')/1e6
        ax.scatter(z.real,z.imag,s=24,c=color,alpha=.55,label=f'{freq} kHz')
        v=plant(subset)
        ax.plot([0,v.real],[0,v.imag],color=color,lw=2)
        ax.plot(v.real,v.imag,'D',ms=6,color=color)
    ax.axvline(0,color='0.6',lw=.7); ax.axhline(0,color='0.6',lw=.7)
    ax.set(title='Optical frequency / MON',xlabel='In phase (MHz/V)',ylabel='Quadrature (MHz/V)',
           aspect='equal')
    ax.legend(frameon=False,fontsize=8)
    for ax in axs:
        ax.grid(alpha=.18); ax.spines[['top','right']].set_visible(False)
    fig.savefig(output/'fli_fld_response.png',dpi=175)
    plt.close(fig)


def main():
    output.mkdir(exist_ok=True)
    rows=[]
    for numbers,setting in groups:
        for number in numbers:
            # 29–32 supplement the requested sweep with earlier baseline frequencies.
            name=f'ALL{number:04d}'
            folder=(Path.home()/'Downloads' if number<33 else usb)/name
            r=fit_record(folder)
            r.update(setting=setting,freq_khz=round(r['drive_hz']/1000),source_directory=str(folder))
            rows.append(r)
    fits = [output_group([r for r in rows if (r['setting'],r['freq_khz'])==key])
            for key in dict.fromkeys((r['setting'],r['freq_khz']) for r in rows)]
    write_csv('per_capture.csv',rows)
    write_csv('group_fits.csv',fits)
    plot(rows,fits)
    for ids in [range(38,54),list(range(38,46))+list(range(47,54)),[54,55],[37],[37,54,55]]:
        group=[r for r in rows if int(r['record'][-2:]) in ids]
        k=plant(group)
        print([r['record'][-2:] for r in group], abs(k),np.angle(k,deg=True))


if __name__=='__main__':
    main()
