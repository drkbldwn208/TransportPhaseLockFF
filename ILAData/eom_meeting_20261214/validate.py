"""Simulate a real optical IF and replay the 14-bit ADCs through the combo FRA RTL.
The two boards' measurement clocks are independent. Only PSDs come from RFSoC I/Q.
Run with OPENBLAS_NUM_THREADS=1. The laboratory demodulator is imported unmodified.
"""
from pathlib import Path
from multiprocessing import Pool
import hashlib, os, subprocess, sys, time, zipfile
import numpy as np
import pandas as pd
from scipy.fft import irfft
here = Path(__file__).resolve().parent
root = here.parents[1]
bin_dir = Path(os.environ.get('SIM_DIR','/tmp/meeting_sim1214'))
sys.path.insert(0,str(root/'red_pitaya_eom_fra'))
import eom_demod
helper_bytes = Path(eom_demod.__file__).read_bytes()
assert hashlib.sha256(helper_bytes).hexdigest() == '9d6136911594c3101b714dcf1f2dd3e5a4635cdeca5fb6e08f5277c086e67256'
bundle_path=root/'red_pitaya_eom_loop_fra/EOM_loop_FRA_125_14_v1_1_PYNQ.zip'
if bundle_path.is_file():
    with zipfile.ZipFile(bundle_path) as bundle:
        assert bundle.read('eom_demod.py') == helper_bytes

fs_hz = 125e6
duration_s = 0.008
n = round(fs_hz*duration_s)
dma_n = n//8
models = pd.read_csv(here/'models.csv')
spectra = dict(np.load(here/'spectra.npz'))
spectra['slow'] = (spectra['slow1'] + spectra['slow2'])/2
f_noise_hz = np.arange(1, int(max(spectra['frequency_hz'])*duration_s)+1)/duration_s
# For a real stationary process, 2 E|X[k]|²/(N fs) = one-sided phase PSD.
# Split that power equally between the two quadratures of the Fourier coefficient.
scale = {key: np.sqrt(n*fs_hz/4*np.interp(f_noise_hz, spectra['frequency_hz'], spectra[key]))
         for key in ['free','slow']}
# Separate stress test. The measured minimum is deeper than the fitted one.
data = pd.read_csv(here.parent/'eom_inverse_20261211/qc/frequency_quality.csv').set_index('frequency_hz')
def response(model, f_hz):
    if model=='null':
        row = data.loc[round(f_hz)]
        return complex(row.real_MHz_per_V, row.imag_MHz_per_V)*1e6
    if model=='mirror':
        # An independent control from the earlier model note. Identical magnitude,
        # but reflect the inferred right-half-plane zero pair into the left half.
        s = 1j*f_hz/1e3
        z = 4.42914126596+219.2806073974j
        return response('signed',f_hz)*(s+z)*(s+z.conjugate())/((s-z)*(s-z.conjugate()))
    p = models.loc[models.model==model]
    f = f_hz/1e3
    c, b, g = p.f0_kHz.values, p.width_kHz.values, p.G_MHz_V.values
    h = p.prompt_MHz_V.iloc[0] + np.sum(g*c*b/(c*c-f*f+1j*f*b))
    return h*np.exp(-2j*np.pi*f_hz*p.delay_s.iloc[0])*1e6

def run_rtl(fcw, frames=0, inputs=None):
    cmd = ['./obj_dir/Veom_loop_fra',str(fcw),str(dma_n),str(frames)]
    raw = subprocess.run(cmd,cwd=bin_dir,input=inputs,stdout=subprocess.PIPE,check=True).stdout
    return np.frombuffer(raw,dtype='<i2')

def experiment(args):
    f_requested, condition, names, repeats, seed0 = args
    fcw = round(f_requested * 2**32/fs_hz)
    f_hz = fcw * fs_hz / 2**32
    if_hz = 3.85e6 if condition=='wide' else 2e6
    psd = 'free' if condition in ('free','wide') else condition
    # Use the actual top-level OUT2 samples, including ROM rounding and latency.
    drive_codes = run_rtl(fcw)
    ref = np.rint(drive_codes*1.086).astype('<i2')  # measured IN2 = 39.76 mVpp
    t = np.arange(len(ref))/fs_hz
    angle = 2*np.pi*f_hz*t
    cosine, sine = np.cos(angle), np.sin(angle)
    # Extract the settled fundamental only. The physical model is a swept-sine
    # steady-state response; 80 ms settling exceeds the longest lifetime by >180x.
    v = ref/8192
    steady = slice(64,n)
    c, s = cosine[steady], sine[steady]
    gram = [[c@c,c@s],[c@s,s@s]]
    a,b = np.linalg.solve(gram,[c@v[steady],s@v[steady]])
    V = complex(a,-b)
    # Optical phase in radians is the integral of the applied FM in hertz.
    H = np.array([response(name,f_hz) for name in names])
    phase_mod = []
    for h in H:
        beta = V*h/(1j*f_hz)
        phase_mod.append(beta.real*cosine-beta.imag*sine)
    results=[]
    for k in range(repeats):
        # Pair the random noise across models and IFs, independent across
        # repeats, grid points and background spectra.
        rng = np.random.default_rng([seed0,fcw,k,int(psd=='slow')])
        phase = 2*np.pi*(if_hz+15790.)*t + rng.uniform(0,2*np.pi)
        rms_band = 0.
        if psd != 'quiet':
            z = rng.normal(size=(2,len(f_noise_hz)))
            bins = scale[psd]*(z[0]+1j*z[1])
            noise = irfft(np.r_[0.,bins],n=n)
            phase += np.r_[noise,noise[:len(ref)-n]]
            band = (f_noise_hz>=195e3)&(f_noise_hz<=245e3)
            rms_band = np.sqrt(2*np.sum(abs(bins[band]/n)**2))
        inputs = np.empty((len(names),len(t),2),dtype='<i2')
        inputs[:,:,1] = ref
        for j, pm in enumerate(phase_mod):
            inputs[j,:,0] = np.rint(8192*.18*np.cos(phase+pm)) # real, 14-bit ADC
        dma = run_rtl(fcw,len(names),inputs.tobytes()).reshape(len(names),dma_n,2)
        for j,name in enumerate(names):
            mixed, drive = dma[j].T/8192
            r = eom_demod.analyze_block(drive,mixed,fs_hz/8,f_hz,if_hz=if_hz,beat_above_lo=True)
            measured = r['h_freq_hz_per_v']/1e6
            results.append([condition, name, k+1, f_requested, f_hz, if_hz, H[j].real/1e6,H[j].imag/1e6,
                            r['valid'],'|'.join(r['flags']),measured.real,measured.imag,
                            2000*r['drive_peak_v'],r['measured_if_hz'],r['background_detuning_p99_hz'],rms_band])
            if f_requested==220500 and k==0 and seed0==1214 and name in ['signed','weak'] and condition in ['free','wide','slow']:
                np.savez_compressed(here/f'trial_{condition}_{name}.npz',
                  adc_counts=inputs[j],dma_counts=dma[j],out2_codes=drive_codes,adc_hz=fs_hz,
                  dma_hz=fs_hz/8,if_hz=if_hz,drive_hz=f_hz,true_FM_Hz_V=H[j],measured_FM_Hz_V=r['h_freq_hz_per_v'])
    return results

columns = ['condition','model','repeat','requested_Hz','frequency_Hz','nominal_IF_Hz',
           'true_real_MHz_V','true_imag_MHz_V','valid','flags','real_MHz_V','imag_MHz_V',
           'drive_mVpp','measured_IF_Hz','background_p99_Hz','noise_band_rad']
if __name__=='__main__':
    grid=data.index.values
    grid=grid[(grid>=195000)&(grid<=245000)].astype(int)
    scenario=sys.argv[1]
    if scenario not in ('main','smoke','null'):
        raise ValueError('Use main, smoke or null.')
    names=['signed','weak','positive','mirror']
    seed=1214
    conditions={'quiet':1, 'free':4, 'slow':4, 'wide':4}
    if scenario=='smoke':
        grid=[195000,207900,213000,219375,220625,225750,245000]
    if scenario=='null':
        # Use each complex mean as a hypothetical known input. All phases
        # near the empirical minimum are conditional on this choice.
        grid=grid[(grid>=220000)&(grid<=221250)]
        seed=4130
        names=['null']
        conditions={'slow':160}
    jobs=[(int(f),c,names,nr,seed) for f in grid for c,nr in conditions.items()]
    started=time.monotonic()
    print(len(grid),'frequencies,',len(jobs),'jobs,',len(names)*sum(conditions.values())*len(grid),'captures',flush=True)
    with Pool(5 if scenario=='null' else 14) as pool, (here/f'{scenario}.csv').open('w') as out:
        for i,rows in enumerate(pool.imap(experiment,jobs,chunksize=1)):
            pd.DataFrame(rows,columns=columns).to_csv(out, index=False, header=i==0)
            if (i+1)%60==0 or i+1==len(jobs):
                print(i+1,round(time.monotonic()-started,1),'s',flush=True)
                out.flush()
