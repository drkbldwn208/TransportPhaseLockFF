"""Check the optical ringdown against the independently measured optical transfer function.

Probe voltage is measured before the preamp. The optical quantity is the envelope
of coherent frequency modulation, referenced to the pre-switch tone.
"""
import json, sys
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.optimize import root
from meeting import here, plt, save, blue, orange, ink, Line2D

archive = here.parent/'eom_ringdown_20261213'
sys.path.insert(0, str(archive))
import analyze as ring
params = pd.read_csv(here/'dip_comparison/causal_parameters.csv')
c, b, g, q = (params[k].values for k in ('center_kHz','width_kHz',
                                          'displacement_MHz_V','quadrature_MHz_V'))

def transfer(s):
    # s denotes physical Laplace frequency divided by 2π, in kHz.
    response = complex(params.prompt_MHz_V.iloc[0])
    for center, width, displacement, quad in zip(c,b,g,q):
        response += width*(center*displacement + s*quad)/(s*s+width*s+center**2)
    return response

def null(x):
    z = transfer(complex(*x))
    return [z.real,z.imag]

solution = root(null,[4.,219.])
assert solution.success and solution.x[0]>0
zero = complex(*solution.x)

def predict(drive_counts, meta, mirror=False):
    """Compute response to the measured burst, with no ringdown fit or alignment."""
    fs=meta['sample_rate_hz']
    voltage=(drive_counts - drive_counts[:meta['pre_samples']].mean())*meta['adc_ranges_v'][1]/8192
    nfft=1<<(2*len(voltage)-1).bit_length()
    s=1j*np.fft.rfftfreq(nfft,1/fs)/1000
    h=transfer(s)*np.exp(-2*np.pi*s*params.delay_ns.iloc[0]*1e-6)
    if mirror:
        # Only reflect the one RHP zero pair, keeping |H| fixed at all frequencies.
        factor=(s+zero)*(s+zero.conjugate())/((s-zero)*(s-zero.conjugate()))
        np.testing.assert_allclose(abs(factor),1,atol=1e-12)
        h*=factor
    fm_hz=np.fft.irfft(np.fft.rfft(voltage,nfft)*h*1e6,nfft)[:len(voltage)]
    # Synthesize the IF and demodulate using the same four-cycle windows.
    phase_turns=np.r_[0,np.cumsum((fm_hz[:-1]+fm_hz[1:])/(2*fs))]
    time_s=np.arange(len(voltage))/fs
    assert meta['beat_above_lo'] and meta['mixer_input']==1
    mixer_counts=(.18*8192/meta['adc_ranges_v'][0])*np.cos(2*np.pi*(meta['if_hz']*time_s+phase_turns))
    samples=np.column_stack([mixer_counts,drive_counts])
    return ring.demodulate(samples,meta,if_hz=meta['if_hz'],adc_ranges_v=meta['adc_ranges_v'])['fm_hz_per_v']/1e3

def run(drive_hz):
    shots,drives=[],[]
    for path in sorted((ring.BASE/ring.MAIN).glob(f'{drive_hz}Hz_*.npz')):
        with np.load(path,allow_pickle=False) as rec:
            meta=json.loads(rec['metadata_json'].item())
            pair=rec['adc_pairs']
        assert meta['pickoff']=='preamp' and meta['eq_mode']=='bypass' and meta['beat_above_lo']
        m=ring.demodulate(pair,meta,if_hz=meta['if_hz'],adc_ranges_v=meta['adc_ranges_v'])
        assert not m['flags'] and m['good_if_fraction']>=.8
        drives.append(pair[:,1])
        shots.append(m)
    assert len(shots)==16
    averaged=ring.coherent_average(shots)
    v_peak=np.mean([s['drive_peak_v'] for s in shots])
    t=averaged['time_s']*1e6
    complex_khz=averaged['fm_hz_per_v']*v_peak/1000
    sem=averaged['fm_sem_hz_per_v']*v_peak/1000
    drive=np.mean(drives,axis=0)
    ref=pd.read_csv(archive/'traces.csv')
    ref=ref[(ref.run==ring.MAIN)&(ref.drive_hz==drive_hz)]
    np.testing.assert_allclose(complex_khz,(ref.i_khz_v+1j*ref.q_khz_v)*v_peak,rtol=1e-7)
    relative=abs(averaged['drive_relative'])
    expected=predict(drive,meta)*v_peak
    mirror=predict(drive,meta,True)*v_peak
    old=ring.predict(drive,meta,True)*v_peak
    np.testing.assert_allclose(old,(ref.pred_i_khz_v+1j*ref.pred_q_khz_v)*v_peak,rtol=1e-7)
    on=(t>-650)&(t<-50)
    post=(t>25)&(t<1000)
    imax=np.argmax(np.where((t>0)&(t<600),abs(complex_khz),0))
    baseline=abs(np.mean(complex_khz[on]))
    print(drive_hz,'baseline / peak at us / drive fraction at peak / max after 25 us',baseline,
          abs(complex_khz[imax]),t[imax],relative[imax],max(relative[post]))
    print('bin width',t[1]-t[0], 'SEM at peak',sem[imax])
    for name,wave in [('old',old),('extended',expected),('mirror',mirror)]:
        print(name,'driven / predicted at data peak / complex tail error RMS (kHz)',
              abs(np.mean(wave[on])),abs(wave[imax]),ring.rms((wave-complex_khz)[post]))
    # Test a fixed post-switch bin against pre-switch emission, keeping each burst paired.
    by_shot=np.stack([s['fm_hz_per_v'] for s in shots])*v_peak/1e3
    idx=np.random.default_rng(220440).integers(0,len(shots),(10000,len(shots)))
    before=abs(np.mean(by_shot[:,on],axis=1)[idx].mean(axis=1))
    after=abs(by_shot[:,imax][idx].mean(axis=1))
    print('95% paired bootstrap, fixed-bin increase',np.percentile(after-before,[2.5,97.5]))
    return pd.DataFrame(dict(drive_hz=drive_hz,time_us=t,relative_drive=relative,
                        I_kHz=complex_khz.real,Q_kHz=complex_khz.imag,n=averaged['valid_count'],
                        optical_kHz=abs(complex_khz),complex_sem_kHz=sem,
                        six_mode_kHz=abs(old),ten_mode_kHz=abs(expected),reflected_kHz=abs(mirror)))

if __name__=='__main__':
    pd.concat([run(f) for f in [219360,220440]]).to_csv(here/'ringdown.csv',index=False)
