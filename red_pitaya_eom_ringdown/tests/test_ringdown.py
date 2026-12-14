"""Exercise raw int16 mixer/drive -> fitted ringdown, without a Red Pitaya."""
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE))
import ringdown as hw
from ringdown_analysis import demodulate, coherent_average, fit_decay


def fixture_shots(drive_hz=219400., mode_hz=219530., tau_s=.00042,
                  sign=1, pre_s=.0002, nshots=8):
    rng = np.random.default_rng(194)
    meta = hw.plan(drive_hz,150,pre_s,.002,.002)
    f = meta["frequency_hz"]
    fs = meta["sample_rate_hz"]
    off = meta["pre_samples"]+meta["burst_samples"]
    t = (np.arange(meta["samples"])-off)/fs
    on = (t >= -meta["burst_samples"]/fs) & (t<0)
    # Measured IN2 has the same random burst phase as the optical excitation.
    # IF phase and linear drift are independent in every repeat.
    for k in range(nshots):
        theta = rng.uniform(-np.pi,np.pi)
        drive = .04*np.cos(2*np.pi*f*t+theta)*on
        tail = np.exp(-np.maximum(t,0)/tau_s)*np.cos(2*np.pi*mode_hz*t+theta+.4)
        fm = 60e3*np.cos(2*np.pi*f*t+theta+.4)*on + 60e3*tail*(t>=0)
        drift = rng.uniform(-40e3,40e3) + rng.uniform(-2e6,2e6)*t
        carrier_phase = rng.uniform(-np.pi,np.pi) + 2*np.pi*np.cumsum(2e6+drift+sign*fm)/fs
        optical = .18*np.cos(carrier_phase) + rng.normal(0,.003,len(t))
        drive += rng.normal(0,.001,len(t))
        counts = np.rint(np.column_stack([optical,drive])*8192).astype(np.int16)
        yield counts, meta


@pytest.mark.parametrize("drive,mode,tau,above",[(219400,219530,420e-6,True),(213000,212900,105e-6,False)])
def test_known_mode(drive, mode, tau, above):
    shotlist = [demodulate(p,m,beat_above_lo=above) for p,m in
                fixture_shots(drive, mode, tau, 1 if above else -1)]
    assert all(not s['flags'] and s['good_if_fraction']>.99 for s in shotlist)
    av = coherent_average(shotlist)
    pre = (av['time_s']<-.00202)
    assert np.median(abs(av['fm_hz_per_v'][pre])) < 8e3
    before = (av['time_s']>-.0007) & (av['time_s']<-.0002)
    H = av['fm_hz_per_v'][before].mean()
    assert abs(abs(H)/1.5e6-1)<.02
    assert abs(np.angle(H)-.4)<.1
    fit = fit_decay(shotlist,drive,stop_s=min(.0014,5*tau))
    print(drive, 'tau us', fit['tau_s']*1e6, 'mode Hz', fit['mode_hz'], 'flags',fit['flags'])
    assert not fit['flags']
    assert abs(fit['tau_s']/tau-1) < .035
    assert abs(fit['mode_hz']-mode) < 20


def test_missing_drive_fade_and_clipping():
    p,m = next(fixture_shots(nshots=1))
    blank=p.copy()
    blank[:,1]=0
    assert 'weak_drive' in demodulate(blank,m)['flags']
    fade=p.copy()
    stop=m['pre_samples']+m['burst_samples']
    fade[stop:stop+2000,0]=0
    result=demodulate(fade,m)
    assert .5 < result['good_if_fraction'] < 1
    rail=demodulate(p,dict(m,adc1_rail=True))
    assert 'adc1_rail' in rail['flags'] and np.isnan(rail['fm_hz_per_v']).all()
    assert max(abs(demodulate(p,m)['drive_relative'][-10:])) < .03


def test_swapping_mixer_and_pickoff_preserves_fm():
    # The unequal input ranges follow their physical cables and ADC lanes.
    pairs, meta = next(fixture_shots(nshots=1))
    a = demodulate(pairs, meta, adc_ranges_v=(1., 20.))
    b = demodulate(pairs[:, ::-1], dict(meta, mixer_input=2), adc_ranges_v=(20., 1.))
    assert a['flags'] == b['flags'] == []
    for key in ('fm_hz_per_v', 'drive_relative', 'drive_peak_v', 'if_peak_v'):
        np.testing.assert_allclose(a[key], b[key])
    # With the mixer on IN2, an IN2 rail invalidates optical FM while the
    # independent IN1 voltage pickoff remains usable.
    b = demodulate(pairs[:, ::-1], dict(meta, mixer_input=2, adc2_rail=True))
    assert 'adc2_rail' in b['flags'] and np.isnan(b['fm_hz_per_v']).all()
    assert np.isfinite(b['drive_relative']).all()
    b = demodulate(pairs[:, ::-1], dict(meta, mixer_input=2, adc1_rail=True))
    assert 'adc1_rail' in b['flags'] and np.isnan(b['drive_relative']).all()


def test_plan_limits():
    m=hw.plan(213e3,150)
    assert m['samples']==65625 and abs(m['frequency_hz']-213e3)<.02
    for args in [(0,150),(213e3,9000),(213e3,1,.0002,2,.002)]:
        with pytest.raises(ValueError):
            hw.plan(*args)


def test_mock_dma_order_and_abort(monkeypatch):
    log=[]
    class Buffer:
        nbytes=4*65625
        physical_address=0x100000
        def invalidate(self): log.append('invalidate')
        def __array__(self,dtype=None,copy=None): return np.zeros((65625,2),np.int16)
        def freebuffer(self): log.append('free')
    class Gpio:
        def __init__(self): self.on=False
        def read(self,reg): return hw.STATUS_ID | int(self.on)*(4 if fail else 1)
        def write(self,reg,val):
            self.on=bool(val)
            log.append(('gpio',reg,val))
    class Dma:
        def __init__(self): self.count=0
        def write(self,reg,val):
            log.append(('dma',reg,val))
            if reg==0x58: self.count=val
        def read(self,reg): return {0x30:0,0x34:0x1002,0x58:self.count}[reg]
    class Eq:
        def __init__(self): self.mode=0
        def read(self,reg):
            assert reg == 8
            return 8 | (self.mode << 1)
        def write(self,reg,val):
            assert reg == 0
            self.mode=val
            log.append(('eq',reg,val))
    d=Dma()
    monkeypatch.setitem(sys.modules,'pynq',SimpleNamespace(MMIO=lambda *a:d,allocate=lambda **kw:Buffer()))
    ol=SimpleNamespace(is_loaded=lambda:True,ip_dict={k:{'phys_addr':0} for k in
                       ['rd_dma','rd_tone','rd_control','rd_window','rd_length','eq_control']},
                       rd_control=Gpio(),rd_tone=Gpio(),rd_window=Gpio(),rd_length=Gpio(),
                       eq_control=Eq())
    fail=False
    assert hw.STATUS_ID == 0x52440200 and hw.read_mode(ol) == 'mute'
    for mode in ('bypass', 'filter'):
        hw.set_mode(ol, mode)
        assert hw.read_mode(ol) == mode
    data,meta=hw.capture(ol,213e3,150)
    assert data.shape==(65625,2)
    assert log.index(('dma',0x58,4*65625))<log.index(('gpio',0,1))
    assert meta['gate_off_sample']==34375 and log[-1]=='free'
    assert meta['eq_mode']=='filter'
    fail=True
    with pytest.raises(RuntimeError,match='Noncontiguous'):
        hw.capture(ol,213e3,150)
    assert not ol.rd_control.on and '_ringdown_dma_buffer' not in vars(ol)
    assert hw.read_mode(ol)=='filter'
    assert [item for item in log if item[0]=='eq'] == [('eq',0,1),('eq',0,2)]

    # Reusing a new notebook with the previous OUT1-muted image must fail
    # before touching an output or starting a DMA.
    ol.rd_control.read=lambda reg: 0x52440100
    before=list(log)
    with pytest.raises(RuntimeError):
        hw.set_mode(ol,'bypass')
    assert log==before
