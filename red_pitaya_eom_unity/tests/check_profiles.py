"""Check control sequencing, all output codes, and optical-band transfer against the design."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
FRA = ROOT.parent/'red_pitaya_eom_fra/rtl'
sys.path.insert(0,str(ROOT))
from make_profiles import common_weights, header, design, ALL_POLES, state_limits

FS = 125e6
N = 250000
SETTLE = 150000
DELAY = 10
TOOLS = Path(os.environ.get('VIVADO_BIN', Path.home()/'tools/Vivado/2024.1/bin'))

def response(p, f_hz):
    """Fundamental voltage response relative to bypass, including averaging and hold."""
    z_inv = np.exp(-2j*np.pi*f_hz/(FS/4))
    H = np.full(len(f_hz),p['DIRECT_GAIN'][0]/2**17,complex)
    for k in range(22):
        pole = 1 + complex(p['POLE_REAL'][k],p['POLE_IMAG'][k])/2**(17+p['POLE_SHIFT'][k])
        r = complex(p['DRIVE_REAL'][k],p['DRIVE_IMAG'][k])/2**(17+p['DRIVE_SHIFT'][k])
        assert abs(pole)<1
        H += .5*(r/(1-pole*z_inv)+r.conjugate()/(1-pole.conjugate()*z_inv))
    box = (np.sinc(f_hz/(FS/4))/np.sinc(f_hz/FS))**2
    return 1+box*H

def recurrence(samples,p):
    avg = (samples.reshape(-1,4).sum(axis=1)<<7).tolist()
    corr = np.array([(x*p['DIRECT_GAIN'][0]) >> 17 for x in avg],dtype=np.int64)
    largest=0
    for k in range(22):
        pr,pi,br,bi,ps,ds = [p[key][k] for key in
                            ('POLE_REAL','POLE_IMAG','DRIVE_REAL','DRIVE_IMAG','POLE_SHIFT','DRIVE_SHIFT')]
        x=y=rx=ry=0
        history=[]
        for v in avg:
            a = ((pr*x-pi*y)>>ps) + ((br*v)>>ds) + rx
            b = ((pi*x+pr*y)>>ps) + ((bi*v)>>ds) + ry
            dx,dy=(a+65536)>>17,(b+65536)>>17
            x+=dx
            y+=dy
            rx,ry=a-(dx<<17),b-(dy<<17)
            history.append(x)
            largest=max(largest,abs(x),abs(y))
        corr+=np.array(history)
    assert largest < 2**24 and np.max(abs(corr))<2**35
    return np.repeat(corr,4),largest

def stimulus():
    rng=np.random.default_rng(3771)
    freq=np.unique(np.r_[1000,5000,9500,np.arange(30e3,801e3,5e3),
                         np.arange(200e3,230.5e3,500),528e3,1e6])
    bins=np.rint(N*freq/FS).astype(int)
    s=np.zeros(N//2+1,complex)
    s[bins]=np.exp(2j*np.pi*rng.random(len(freq)))
    x=np.fft.irfft(s,N)
    x=np.rint(x*4700/max(abs(x))).astype(np.int64)
    # A full-scale sample with sign opposite to its four-sample average
    # stresses saturation on both sides even for a highly attenuating EQ.
    wave=np.r_[x[-SETTLE:],x,np.full(4000,8191),np.full(4000,-8192),np.full(4000,8191),
               np.tile([8191,8191,8191,-8192],500),np.tile([-8192,-8192,-8192,8191],500),
               np.zeros(76000),np.zeros(128),rng.integers(-8192,8192,2048),np.zeros(64)].astype(np.int64)
    mode=np.repeat([2,0,1,0],[N+SETTLE+92000,128,2048,64])
    return wave,mode,freq,bins

def simulate(wave,mode,work):
    rtl=ROOT/'rtl'
    data=((mode<<16)|(wave&65535)).astype('>u4')
    np.tile(data,3).astype('>u4').tofile(work/'input.bin')
    (work/'length.txt').write_text(str(len(wave)))
    shutil.copy(FRA/'eom_sine_q13.mem',work)
    for exe,args in [
        ('xvlog',['-sv','-i',str(rtl),str(rtl/'complex_mode.v'),str(rtl/'falc_equalizer.sv'),
               str(FRA/'eom_fra_core.v'),str(rtl/'eom_falc_controller.v'),str(ROOT/'tests/test_profiles.sv')]),
        ('xelab',['-timescale','1ns/1ps','tb','-s','profiles']),
        ('xsim',['profiles','-runall'])]:
        run=subprocess.run([str(TOOLS/exe),*args],cwd=work,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
        if run.returncode or 'Fatal:' in run.stdout:
            raise RuntimeError(run.stdout)
        if exe=='xsim':
            assert run.stdout.count('PASS profile')==3,run.stdout
    return np.fromfile(work/'output.bin',dtype='<u2').reshape(3,len(wave))

def check(wave,mode,freq,bins,word,name,p):
    corr,largest=recurrence(wave,p)
    data=np.r_[np.zeros(DELAY,dtype=int),wave[:-DELAY]]<<9
    wet=np.r_[np.zeros(DELAY,dtype=int),corr[:-DELAY]]
    applied=np.r_[0,mode[:-1]]
    cmd=np.where(applied==0,0,data+np.where(applied==2,wet,0))
    expected=np.clip((cmd+256)>>9,-8192,8191)
    clip=(cmd>8191*512)|(cmd< -8192*512)
    for i in range(1,len(word)):
        clip[i]=clip[i] or (clip[i-1] and mode[i]!=0)
    y=((word&16383).astype(np.int32)^8192)-8192
    np.testing.assert_array_equal(y,expected)
    np.testing.assert_array_equal(word>>14,clip)
    assert not clip[:N+SETTLE].any()
    assert (cmd > 8191*512).any() and (cmd < -8192*512).any()
    use=slice(SETTLE,SETTLE+N)
    measured=np.fft.rfft(y[use])[bins]/np.fft.rfft(wave[use])[bins]
    measured*=np.exp(2j*np.pi*freq*DELAY/FS)
    target=response(p,freq)
    delta=measured/target
    dense=np.arange(3e4,800001,25)
    from unity_fit import FS_HZ
    delay = np.exp(-2j*np.pi*dense/FS_HZ)
    direct, coeffs = design(name)
    ideal = np.full(len(dense),direct,complex)
    for r,pole in zip(coeffs,ALL_POLES):
        ideal += .5*(r/(1-pole*delay)+r.conjugate()/(1-pole.conjugate()*delay))
    ideal = 1+ideal*(np.sinc(dense/FS_HZ)/np.sinc(dense/FS))**2
    shared=response(p,dense)
    table=pd.DataFrame(dict(profile=name,frequency_hz=freq,model_gain=abs(target),rtl_gain=abs(measured),
                  rtl_phase_deg=np.angle(measured,deg=True),error_db=20*np.log10(abs(delta)),
                  error_deg=np.angle(delta,deg=True)))
    resolved=abs(target)>.005
    stats=dict(state_bound_fraction=max(state_limits(p)),samples=len(y),tones=len(freq),state_peak_fraction=largest/2**24,
             max_common_grid_complex_error=float(max(abs(ideal-shared))),
             max_rtl_error_dB_gain_above_0p005=max(abs(table.error_db[resolved])),
             max_rtl_error_deg_gain_above_0p005=max(abs(table.error_deg[resolved])),
             max_rtl_complex_error=float(max(abs(measured-target))))
    print(name,stats,flush=True)
    assert stats['max_rtl_complex_error'] < .0005 and stats['max_common_grid_complex_error'] < .0005
    return table,stats

if __name__=='__main__':
    profiles=common_weights()
    assert (ROOT/'rtl/controller_modes.svh').read_text()==header(profiles)
    wave,mode,freq,bins=stimulus()
    with tempfile.TemporaryDirectory(prefix="eom_profiles_test_") as folder:
        records=simulate(wave,mode,Path(folder))
    tables=[]
    summary={}
    for (name,p),word in zip(profiles.items(),records):
        table,summary[name]=check(wave,mode,freq,bins,word,name,p)
        tables.append(table)
    pd.concat(tables).to_csv(ROOT/'validation/rtl_bode.csv',index=False,float_format='%.9g')
    (ROOT/'validation/rtl_checks.json').write_text(json.dumps(summary,indent=2)+'\n')
