"""Check capture packing/cleanup without hardware, and FM gain against known data."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import importlib.util
import json
import tempfile
import unittest
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('iq',ROOT/'python_scripts/laser_iq_capture.py')
iq=importlib.util.module_from_spec(spec);spec.loader.exec_module(iq)

class Buffer(np.ndarray):
    def __new__(cls,shape,dtype):
        obj=np.zeros(shape,dtype=dtype).view(cls);obj.freed=False;return obj
    def freebuffer(self):self.freed=True

class GPIO:
    def __init__(self):self.values={0:0,8:0};self.writes=[]
    def read(self,address):return self.values[address]
    def write(self,address,value):self.values[address]=value;self.writes.append((address,value))

class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.ol=SimpleNamespace()
        for prefix in ['pll_','pll2_']:
            for name in ['frequency','control','acquisition','acquisition_status','tracking','scan','sweep','direct','iir','iir_feed','iir_pole']:
                setattr(self.ol,prefix+name,GPIO())
            getattr(self.ol,prefix+'acquisition_status').values[8]=0xB0000000
        self.buffer=None;self.stopped=False;self.error_flags=0
        def allocate(shape,dtype):
            self.buffer=Buffer(shape,dtype);return self.buffer
        self.pynq=SimpleNamespace(allocate=allocate)
        monitor=GPIO();monitor.values[8]=0x10
        receiver=SimpleNamespace(idle=False)
        def transfer(buffer):
            buffer[:,0]=-345*256;buffer[:,1]=678*256
        receiver.transfer=transfer;receiver.wait=lambda:None
        def stop():self.stopped=True
        receiver.stop=stop;receiver.start=lambda:None
        original_write=monitor.write
        def write(address,value):
            original_write(address,value)
            if value&1:
                monitor.values[8]=(value>>8)<<8 | 0x12 | self.error_flags
                receiver.idle=True
            else:monitor.values[8]=0x10
        monitor.write=write
        self.ol.laser_iq_control=monitor
        self.ol.laser_iq_dma=SimpleNamespace(recvchannel=receiver,mmio=SimpleNamespace(read=lambda addr:0))

    def test_muted_channel_capture_and_file(self):
        with tempfile.TemporaryDirectory() as folder,patch.dict('sys.modules',pynq=self.pynq):
            path=Path(folder)/'record.npz'
            r=iq.capture_iq(self.ol,samples=40,channel=1,decimation_log2=4,save_path=path)
            self.assertTrue(path.exists())
            with np.load(path) as saved:self.assertEqual(float(saved['sample_rate_hz']),15.36e6)
        np.testing.assert_equal(r['i_adc_counts'],678)
        np.testing.assert_equal(r['q_adc_counts'],-345)
        self.assertTrue(self.buffer.freed)
        self.assertEqual(self.ol.laser_iq_control.read(0),0)
        self.assertFalse(self.stopped)
        self.assertEqual(self.ol.pll2_control.writes,[])
        self.assertEqual(json.loads(r['metadata_json'])['adc'],'225/1')

    def test_lost_record_rejected_and_released(self):
        self.error_flags=4
        with patch.dict('sys.modules',pynq=self.pynq),self.assertRaisesRegex(RuntimeError,'Invalid I/Q'):
            iq.capture_iq(self.ol,samples=32)
        self.assertTrue(self.buffer.freed)
        self.assertEqual(self.ol.laser_iq_control.read(0),0)

    def test_busy_monitor_is_not_reset(self):
        self.ol.laser_iq_control.values[0]=1
        with patch.dict('sys.modules',pynq=self.pynq),self.assertRaisesRegex(RuntimeError,'already armed'):
            iq.capture_iq(self.ol,samples=32)
        self.assertEqual(self.ol.laser_iq_control.writes,[])

    def test_interrupt_stops_dma_before_free(self):
        def interrupted(address,value):
            if value&1:raise KeyboardInterrupt
        self.ol.laser_iq_control.write=interrupted
        with patch.dict('sys.modules',pynq=self.pynq),self.assertRaises(KeyboardInterrupt):
            iq.capture_iq(self.ol,samples=32)
        self.assertTrue(self.stopped);self.assertTrue(self.buffer.freed)

    def test_maximum_length_and_one_second(self):
        p=iq.plan(7_680_000,5)
        self.assertEqual(p['duration_s'],1)
        self.assertEqual(p['dma_bytes'],61_440_000)
        self.assertEqual(iq.plan(iq.MAX_SAMPLES,5)['dma_bytes'],2**26-8)
        for n,d in [(2**23,5),(0,5),(16,17),(20,-1)]:
            with self.assertRaises(ValueError):iq.plan(n,d)

    def test_phase_fit_known_fm_with_drift_and_am(self):
        fs=7.68e6;n=100000;t=np.arange(n)/fs;f=50000.0
        phase=0.7+2*np.pi*700*t+0.2*np.cos(2*np.pi*f*t+0.8)
        amplitude=3000*(1+0.3*np.cos(2*np.pi*2000*t))
        r={'i_adc_counts':amplitude*np.cos(phase),'q_adc_counts':amplitude*np.sin(phase),'sample_rate_hz':fs}
        fitted=iq.phase_response(r,f,drive_peak_V=.01)
        self.assertAlmostEqual(fitted['phase_peak_rad'],.2,places=10)
        self.assertAlmostEqual(fitted['frequency_gain_hz_per_V'],1e6,places=4)
        self.assertAlmostEqual(fitted['mean_frequency_offset_hz'],700,places=8)
        self.assertLess(fitted['residual_phase_rms_rad'],1e-10)

if __name__=='__main__':unittest.main()
