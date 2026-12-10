"""Run in a scratch directory: generate stimulus, run test_equalizer.sv, then check."""
import sys
import numpy as np
from design import response, design

freq = np.array([1000.,60000.,207600.,208575.,209500.,295900.,297850.,300000.,400000.])
fs = 125e6
n = 550000
t = np.arange(n)/fs
signal = np.rint(sum(320*np.sin(2*np.pi*f*t+.31*i) for i,f in enumerate(freq))).astype(int)
rng = np.random.default_rng(123)
bypass = rng.integers(-8192,8192,1024)
clip_test = np.rint(8000*np.sin(2*np.pi*295900*t[:100000])).astype(int)
samples = np.r_[bypass, signal, clip_test, np.zeros(100,dtype=int)]
modes = np.repeat([1,2,2,0],[len(bypass),len(signal),len(clip_test),100])
if sys.argv[1]=='stimulus':
    np.savetxt('stimulus.txt',np.c_[modes,samples],fmt='%d')
else:
    y,clip=np.loadtxt('output.txt',dtype=int).T
    assert len(y)==len(samples)
    np.testing.assert_array_equal(y[12:len(bypass)], bypass[2:-10])
    assert not clip[:len(bypass)+n].any() and clip[-110] and not clip[-1]
    assert (y[-80:]==0).all()
    start=250000
    basis=np.column_stack([g(2*np.pi*f*t[start:]) for f in freq for g in (np.cos,np.sin)])
    def phasors(x):
        c=np.linalg.lstsq(basis,x[start:],rcond=None)[0]
        return c[::2]-1j*c[1::2]
    h=phasors(y[len(bypass):len(bypass)+n])/phasors(signal)
    model=response(freq)*np.exp(-2j*np.pi*freq*10/fs)
    error=h/model
    print('Maximum magnitude and phase error against quantized model:',
          max(abs(20*np.log10(abs(error)))), 'dB,',max(abs(np.angle(error,deg=True))),'deg')
    assert max(abs(error-1))<0.005
    _,cs,_=design()
    for pr,pi,br,bi in cs/2**17:
        # Conservative bound including state rounding, for any 14-bit input sequence.
        assert (abs(complex(br,bi))*8192+0.5*2**0.5/512)/(1-abs(complex(pr,pi))) < 32768
    print('Passed bypass, multitone, saturation, sticky flag, mute and state bounds.')
