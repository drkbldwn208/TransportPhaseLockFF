"""Check each saved raw mixer trial against the archived DMA block, then demodulate."""
from validate import here, np, run_rtl, fs_hz, eom_demod

files = sorted(here.glob('trial_*.npz'))
assert len(files)==6
for path in files:
    with np.load(path) as trial:
        f=float(trial['drive_hz'])
        fcw=round(f*2**32/fs_hz)
        assert np.array_equal(trial['out2_codes'],run_rtl(fcw))
        counts=run_rtl(fcw,1,trial['adc_counts'].tobytes()).reshape(-1,2)
        assert np.array_equal(trial['dma_counts'],counts)
        mixer_v, drive_v = counts.T/8192
        r=eom_demod.analyze_block(drive_v,mixer_v,float(trial['dma_hz']),f,
              if_hz=float(trial['if_hz']),beat_above_lo=True)
        assert np.isclose(r['h_freq_hz_per_v'],trial['measured_FM_Hz_V'],equal_nan=True)
        print(path.name, 'DMA identical', r['flags'] or f"FM {r['h_freq_hz_per_v']/1e6:.3f} MHz/V")
