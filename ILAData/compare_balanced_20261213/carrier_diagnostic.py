"""Offline diagnostic for the beat. Subtract chosen Fourier bands of relative phase.

Preserve the linear drift, amplitude, all other spectral components and the
original time axis. This cannot predict the response after retuning feedback.
"""
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import signal, fft

folder = Path.home()/'Downloads/laser_iq_records'
profiles = [('no RP, FLI 9', path) for path in sorted(folder.parent.glob('custom amplifier*045[23]*.npz'))]
for label,pattern in [('original RP, FLI 9','FLI 9 with RP_ch0*.npz'),
                      ('original RP, FLI 6 + FLD 7','FLI 6 FLD 7 with RP_ch0*.npz'),
                      ('02-01','*020111_558344.npz'),('02-10','*021026_146495.npz')]:
    profiles.extend((label, p) for p in sorted(folder.glob(pattern)))

def carrier_pct(z):
    return 100*abs(z.mean())**2/np.mean(abs(z)**2)

def measure(path):
    with np.load(path) as d:
        fs = float(d['sample_rate_hz'])
        raw = d['i_adc_counts'].astype(float)+1j*d['q_adc_counts']
    filt = signal.butter(8,2e6,fs=fs,output='sos')
    edge = int(round(fs/3750))
    z = signal.sosfiltfilt(filt,raw)[edge:-edge]
    n = len(z)
    assert max(abs(np.angle(z[1:]*z[:-1].conj()))) < np.pi/2
    phase = np.unwrap(np.angle(z))
    # Remove endpoint mismatch for the FFT only. No frequency correction of z.
    ph_fft = fft.rfft(phase-np.linspace(phase[0],phase[-1],n))
    f = fft.rfftfreq(n,1/fs)
    row = dict(file=path.name, duration_ms=1e3*len(raw)/fs,raw_pct=carrier_pct(raw),
               filtered_pct=carrier_pct(z))
    for lo,hi in [(205,225),(300,380),(100,1000)]:
        band=(f>=lo*1e3)&(f<hi*1e3)
        phi = fft.irfft(np.where(band,ph_fft,0),n=n)
        row[f'rms_{lo}_{hi}_kHz_rad']=np.std(phi)
        row[f'without_{lo}_{hi}_kHz_pct']=carrier_pct(z*np.exp(-1j*phi))
    return row

if __name__ == '__main__':
    metrics = pd.DataFrame([dict(profile=label, **measure(path)) for label,path in profiles])
    print(metrics.drop(columns=['file']).round(3).to_string(index=False))
    metrics.to_csv(Path(__file__).with_suffix('.csv'),index=False)
