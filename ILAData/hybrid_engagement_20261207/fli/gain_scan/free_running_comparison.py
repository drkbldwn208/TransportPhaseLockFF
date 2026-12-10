"""Compare measured beat phase noise before and after closing the EOM loop."""
import csv
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from scipy import signal

directory = Path(__file__).resolve().parent
downloads = Path.home() / 'Downloads'
captures = [('Free running', 'FreeRunning*235410*.npz', '#2e363b'),
            ('Piezo only, run 1', 'FreqLockOnly*234521*.npz', '#379387'),
            ('Piezo only, run 2', 'FreqLockOnly*234633*.npz', '#75a69d'),
            ('FLI 9, X-box 50.6', 'ScopeCapture*211835*.npz', '#2974a2'),
            ('FLI 9, X-box 60.6', 'ScopeCapture*212032*.npz', '#c55c32')]


def frequency_noise(path, filter_iq=True):
    with np.load(path) as data:
        iq = data['i_adc_counts'].astype(np.complex64)
        iq.imag = data['q_adc_counts']
        fs_hz = float(data['sample_rate_hz'])
    # Recenter before differencing; the free beat is near the D3 Nyquist edge.
    rotation = np.angle(np.mean(iq[1:] * iq[:-1].conj(), dtype=np.complex128))
    iq *= np.exp(-1j * rotation * np.arange(len(iq)))
    if filter_iq:
        # Reject the broadband receiver pedestal before extracting phase.
        sos = signal.butter(4, 3e6, fs=fs_hz, output='sos')
        iq = signal.sosfiltfilt(sos, iq)
    fm_hz = fs_hz / (2*np.pi) * np.angle(iq[1:] * iq[:-1].conj())
    fm_hz -= np.mean(fm_hz, dtype=np.float64)
    out_hz = 3.84e6
    ratio = int(round(fs_hz/out_hz))
    assert np.isclose(fs_hz, ratio*out_hz)
    fm_hz = signal.resample_poly(fm_hz, 1, ratio)[32:-32]
    f_hz, psd = signal.welch(fm_hz, fs=out_hz, nperseg=32768, window='hann')
    # Exact finite-difference conversion from Hz²/Hz into rad²/Hz.
    f_hz, psd = f_hz[1:], psd[1:]
    return f_hz, psd, psd/(f_hz*np.sinc(f_hz/fs_hz))**2


def main():
    fig, ax = plt.subplots(figsize=(8.1, 4.55), layout='constrained')
    rows = []
    for label, glob, color in captures:
        path, = downloads.glob(glob)
        for filter_iq in ([True, False] if label == 'Free running' else [True]):
            f_hz, s_nu, s_phi = frequency_noise(path, filter_iq)
            for lo, hi in [(10,100), (100,180), (180,230), (200,300), (100,500), (100,1000)]:
                use = (f_hz >= lo*1000) & (f_hz < hi*1000)
                df_hz = f_hz[1]-f_hz[0]
                rows.append(dict(label=label, filename=path.name, iq_3MHz_filter=filter_iq,
                                 low_khz=lo, high_khz=hi, rms_phase_rad=np.sqrt(s_phi[use].sum()*df_hz),
                                 rms_frequency_hz=np.sqrt(s_nu[use].sum()*df_hz)))
            if filter_iq:
                edges = np.geomspace(20e3, 1e6, 260)
                counts, _ = np.histogram(f_hz, bins=edges)
                area, _ = np.histogram(f_hz, bins=edges, weights=s_phi.astype(float))
                ax.loglog(np.sqrt(edges[1:]*edges[:-1]),np.sqrt(area/counts),color=color,
                          linestyle='--' if 'run 2' in label else '-',label=label,lw=1.4)
    ax.axvspan(180e3,230e3,color='#edaf51',alpha=.15)
    ax.set(xlabel='Fourier frequency (Hz)', ylabel='Beat phase noise (rad/√Hz)',
           title='Phase fluctuations on the free and locked optical beats',xlim=(20e3,1e6))
    ax.grid(alpha=.22,which='both')
    ax.legend(frameon=False,ncol=2,fontsize=8)
    fig.savefig(directory/'free_running_vs_locked.png',dpi=165)
    with (directory/'free_running_vs_locked.csv').open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


if __name__ == '__main__':
    main()
