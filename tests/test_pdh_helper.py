"""PDH helper: physical units, phase-only updates, and RFDC channel isolation."""
import math
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
import pdh_tones as pdh


class GPIO:
    def __init__(self, values=None):
        self.values = values or {}
        self.writes = []
    def read(self, address):
        return self.values.get(address, 0)
    def write(self, address, value):
        self.writes.append((address,value))
        self.values[address] = value


class MixerBlock:
    """Model the RFDC driver's shared AUTO flag separately from hardware scale."""
    def __init__(self, driver_state):
        self.driver_state = driver_state
        self.settings = {'Freq':77.0, 'FineMixerScale':0}
        self.hardware_scale = 2
        self.NyquistZone = 2
        self.InterpolationFactor = 4
        self.BlockStatus = {'DataPathClocksStatus':1, 'IsFIFOFlagsAsserted':0}
        self.ResetNCOPhase = Mock()
        self.UpdateEvent = Mock()

    @property
    def MixerSettings(self):
        result = dict(self.settings)
        result['FineMixerScale'] = self.hardware_scale if self.driver_state.explicit_scale else 0
        return result

    @MixerSettings.setter
    def MixerSettings(self, settings):
        self.settings = dict(settings)
        scale = settings['FineMixerScale']
        self.driver_state.explicit_scale = scale != 0
        self.hardware_scale = scale if scale else (1 if settings.get('MixerMode') == 3 else 2)


class PDHHelper(unittest.TestCase):
    def setUp(self):
        self.constants = SimpleNamespace(EVNT_SRC_IMMEDIATE=0, MIXER_TYPE_FINE=2,
            MIXER_TYPE_COARSE=1, MIXER_MODE_C2R=2, MIXER_MODE_R2R=4,
            COARSE_MIX_BYPASS=16, MIXER_SCALE_1P0=1, MIXER_SCALE_AUTO=0,
            MIXER_SCALE_0P7=2, EVENT_MIXER=1)
        context = patch.dict(sys.modules, xrfdc=self.constants)
        context.start(); self.addCleanup(context.stop)
        driver_state = SimpleNamespace(explicit_scale=False)
        block = lambda: MixerBlock(driver_state)
        tiles = [SimpleNamespace(blocks=[block() for _ in range(4)]) for _ in range(3)]
        tiles[0].blocks[2].InterpolationFactor=2
        tiles[2].blocks[0].InterpolationFactor=2
        tiles[2].blocks[1].InterpolationFactor=2
        for tile in tiles:
            tile.StartUp = Mock()
            tile.PLLLockStatus = 2
            tile.FIFOStatus = 1
        tile_status = [{'TileState':15} for _ in tiles]
        tiles[2].StartUp.side_effect = lambda: tile_status[2].update(TileState=15)
        self.ol = SimpleNamespace(pdh_version=GPIO({0:pdh.PDH3}),
            pdh_control=GPIO({0:0,8:128}), pdh_amplitudes=GPIO(),
            pdh_carrier_frequency=GPIO({0:98170681051429&0xffffffff,8:98170681051429>>32}),
            pdh_modulation_frequency=GPIO({0:4908534052571&0xffffffff,8:4908534052571>>32}),
            usp_rf_data_converter_0=SimpleNamespace(dac_tiles=tiles, IPStatus={'DACTileStatus':tile_status},
                read=Mock(side_effect=lambda address: {0xA888:
                    0xC03 | (0x10 if tiles[1].blocks[2].hardware_scale == 1 else 0)}[address])),
            ip_dict={'usp_rf_data_converter_0':{'parameters':{
                'DAC_Data_Width20':14,'DAC_Interpolation_Mode20':2,'DAC2_Clock_Source':5,
                'DAC_Data_Width02':8,'DAC_Interpolation_Mode02':2,
                'DAC_Data_Width21':14,'DAC_Interpolation_Mode21':2,
                'DAC0_Sampling_Rate':3.93216,'DAC2_Sampling_Rate':6.88128}}})
        def clear_sticky(address, mask):
            for t,b in ((2,0), (2,1), (2,2), (0,2)):
                if address == 0x6014 + t*0x4000 + b*0x400:
                    tiles[t].blocks[b].BlockStatus['IsFIFOFlagsAsserted'] &= ~mask
                    return
            self.fail(f'Invalid FIFO write 0x{address:x}')
        self.ol.usp_rf_data_converter_0.write=Mock(side_effect=clear_sticky)
        original = self.ol.pdh_control.write
        def acknowledge(address, value):
            original(address,value)
            self.ol.pdh_control.values[8]=128|(value&7)
        self.ol.pdh_control.write=acknowledge

    def test_frequency_commands_preserve_levels_and_rf_mixers(self):
        pdh.configure(self.ol,carrier_amplitude=.4,reference_amplitude=.2)
        before=dict(self.ol.pdh_amplitudes.values)
        blocks=[self.ol.usp_rf_data_converter_0.dac_tiles[t].blocks[b] for t,b in ((2,0),(0,2))]
        for block in blocks:block.UpdateEvent.reset_mock()
        for hz in (.8e9,1e9,1.2e9+1,1.3e9):
            result=pdh.set_frequency(self.ol,carrier_hz=hz)
            self.assertLess(abs(result['carrier_target_hz']-hz),1e-5)
            self.assertEqual(before,self.ol.pdh_amplitudes.values)
        for block in blocks:block.UpdateEvent.assert_not_called()
        self.assertAlmostEqual(pdh.SLEW_HZ_PER_S,3076171.875)
        with self.assertRaises(ValueError):pdh.set_fcw(self.ol,carrier_fcw=2**48)
        with self.assertRaises(ValueError):pdh.set_frequency(self.ol,carrier_hz=1.4e9)

    def test_configure_only_two_requested_channels(self):
        result=pdh.configure(self.ol,carrier_amplitude=.6,sideband_amplitude=.15,
                             reference_amplitude=.4,reference_phase_deg=90)
        self.assertAlmostEqual(result['carrier_target_hz'],1.2e9,places=4)
        self.assertAlmostEqual(result['modulation_target_hz'],60e6,places=4)
        self.assertAlmostEqual(result['reference_phase_deg'],90)
        tiles=self.ol.usp_rf_data_converter_0.dac_tiles
        self.assertEqual(tiles[2].blocks[0].MixerSettings['Freq'],0)
        self.assertEqual(tiles[0].blocks[2].MixerSettings['CoarseMixFreq'],16)
        for tile_index, tile in enumerate(tiles):
            tile.StartUp.assert_not_called()
            for block_index, block in enumerate(tile.blocks):
                block.ResetNCOPhase.assert_not_called()
                if (tile_index,block_index) not in ((2,0),(0,2)):
                    self.assertEqual(block.settings,{'Freq':77.0,'FineMixerScale':0})
                    block.UpdateEvent.assert_not_called()

    def test_pdh4_uses_two_same_tile_blocks_and_clears_only_their_latches(self):
        self.ol.pdh_version.values[0] = pdh.PDH4
        rf = self.ol.usp_rf_data_converter_0
        rf.dac_tiles[2].blocks[1].BlockStatus['IsFIFOFlagsAsserted'] = 3
        rf.dac_tiles[2].blocks[2].BlockStatus['IsFIFOFlagsAsserted'] = 3
        before = pdh.fifo_status(self.ol)
        self.assertEqual(set(before), {'DAC230/0','DAC230/1'})
        self.assertTrue(before['DAC230/1']['underflow'] and before['DAC230/1']['overflow'])
        rf.write.assert_not_called()
        pdh.configure(self.ol, recover_tile230=True)
        rf.write.assert_called_once_with(0xE414, 3)
        self.assertTrue(pdh.fifo_status(self.ol)['DAC230/1']['healthy'])
        self.assertEqual(rf.dac_tiles[2].blocks[2].BlockStatus['IsFIFOFlagsAsserted'], 3)
        for tile in rf.dac_tiles:
            tile.StartUp.assert_not_called()
        rf.dac_tiles[2].blocks[1].UpdateEvent.assert_called_once()
        rf.dac_tiles[0].blocks[2].UpdateEvent.assert_not_called()
        rf.dac_tiles[2].blocks[2].UpdateEvent.assert_not_called()

    def use_pdh5(self):
        self.ol.pdh_version.values[0] = pdh.PDH5
        params = self.ol.ip_dict['usp_rf_data_converter_0']['parameters']
        params.update(DAC_Data_Width22=14, DAC_Interpolation_Mode22=2,
                      DAC_Mixer_Mode20=2, DAC_Mixer_Type20=1,
                      DAC_Mixer_Mode22=2, DAC_Mixer_Type22=1,
                      DAC_Mixer_Mode02=0, DAC_Mixer_Type02=2, DAC_Interpolation_Mode02=4)
        self.ol.usp_rf_data_converter_0.dac_tiles[2].blocks[2].InterpolationFactor=2

    def test_pdh5_recovers_reference_and_preserves_85mhz_lp(self):
        self.use_pdh5()
        rf = self.ol.usp_rf_data_converter_0
        ref = rf.dac_tiles[2].blocks[2]
        ref.BlockStatus['IsFIFOFlagsAsserted'] = 3
        lp = rf.dac_tiles[0].blocks[2]
        lp.settings.update(Freq=85.0, MixerType=2, MixerMode=2)
        lp.BlockStatus['IsFIFOFlagsAsserted'] = 3
        before = dict(lp.settings)
        rf.write.side_effect = None  # Both ref flags recur after clearing.
        with self.assertRaisesRegex(RuntimeError, 'PDH muted'):
            pdh.configure(self.ol, recover_tile230=False)
        rf.dac_tiles[2].StartUp.assert_not_called()
        def restart():
            self.assertEqual(self.ol.pdh_control.read(8)&3, 0)
            ref.BlockStatus['IsFIFOFlagsAsserted'] = 0
        rf.dac_tiles[2].StartUp.side_effect = restart
        pdh.configure(self.ol, reference_amplitude=.1)
        self.assertEqual(set(pdh.fifo_status(self.ol)), {'DAC230/0','DAC230/2'})
        self.assertTrue(pdh.fifo_status(self.ol)['DAC230/2']['healthy'])
        self.assertTrue(all(call.args == (0xE814,3) for call in rf.write.call_args_list))
        rf.write.assert_called_with(0xE814, 3)
        rf.dac_tiles[2].StartUp.assert_called_once()
        rf.dac_tiles[0].StartUp.assert_not_called()
        rf.dac_tiles[2].blocks[1].UpdateEvent.assert_not_called()
        lp.UpdateEvent.assert_not_called()
        self.assertEqual(lp.settings, before)
        self.assertEqual(lp.BlockStatus['IsFIFOFlagsAsserted'], 3)

    def test_pdh5_persistent_fault_remains_muted_after_one_retry(self):
        self.use_pdh5()
        rf = self.ol.usp_rf_data_converter_0
        rf.write.side_effect = None
        rf.dac_tiles[2].blocks[0].BlockStatus['IsFIFOFlagsAsserted'] = 2
        with self.assertRaisesRegex(RuntimeError, 'PDH muted'):
            pdh.configure(self.ol, carrier_amplitude=.3)
        rf.dac_tiles[2].StartUp.assert_called_once()
        self.assertEqual(self.ol.pdh_control.read(8)&3, 0)

    def test_pdh5_rejects_old_hwh_before_mixer_writes(self):
        self.ol.pdh_version.values[0] = pdh.PDH5
        with self.assertRaisesRegex(ValueError, 'DAC_Data_Width22'):
            pdh.configure(self.ol)
        self.assertEqual(self.ol.pdh_control.writes, [])

    def test_recurrent_fault_on_running_tile_requires_explicit_shared_tile_recovery(self):
        rf = self.ol.usp_rf_data_converter_0
        status = rf.dac_tiles[2].blocks[0].BlockStatus
        status['IsFIFOFlagsAsserted'] = 3
        rf.write.side_effect = None  # Simulate immediate reassertion after W1C.
        with self.assertRaisesRegex(RuntimeError, 'PDH muted'):
            pdh.configure(self.ol)
        self.assertEqual(self.ol.pdh_control.read(8)&3, 0)
        self.assertEqual(rf.dac_tiles[2].StartUp.call_count, 0)
        rf.dac_tiles[2].StartUp.side_effect = lambda: status.update(IsFIFOFlagsAsserted=0)
        pdh.configure(self.ol, recover_tile230=True)
        rf.dac_tiles[2].StartUp.assert_called_once()
        rf.dac_tiles[0].StartUp.assert_not_called()
        rf.dac_tiles[1].StartUp.assert_not_called()

    def test_persistent_fault_after_recovery_or_on_other_tile_keeps_outputs_muted(self):
        rf = self.ol.usp_rf_data_converter_0
        rf.write.side_effect = None
        for tile, block in ((0,2), (2,0)):
            rf.dac_tiles[tile].blocks[block].BlockStatus['IsFIFOFlagsAsserted'] = 1
            with self.assertRaisesRegex(RuntimeError, 'PDH muted'):
                pdh.configure(self.ol, recover_tile230=True)
            rf.dac_tiles[tile].blocks[block].BlockStatus['IsFIFOFlagsAsserted'] = 0
            self.assertEqual(self.ol.pdh_control.read(8)&3, 0)
            self.assertEqual(rf.dac_tiles[2].StartUp.call_count, int(tile==2))
        rf.dac_tiles[0].StartUp.assert_not_called()
        rf.dac_tiles[1].StartUp.assert_not_called()

    def test_enable_time_fifo_failure_mutes_both_paths(self):
        rf = self.ol.usp_rf_data_converter_0
        write_control = self.ol.pdh_control.write
        def inject_fault(address, value):
            write_control(address, value)
            if value & 3:
                rf.dac_tiles[2].blocks[0].BlockStatus['IsFIFOFlagsAsserted'] = 2
        self.ol.pdh_control.write = inject_fault
        with self.assertRaisesRegex(RuntimeError, 'after enabling'):
            pdh.configure(self.ol, carrier_amplitude=.3, recover_tile230=True)
        self.assertEqual(self.ol.pdh_control.read(8)&3, 0)

    def test_unlocked_pll_cannot_qualify_even_when_fifo_latches_are_clear(self):
        rf = self.ol.usp_rf_data_converter_0
        rf.dac_tiles[2].PLLLockStatus = 1
        self.assertIsNone(pdh.fifo_status(self.ol)['DAC230/0']['flags'])
        with self.assertRaisesRegex(RuntimeError, 'PDH muted'):
            pdh.configure(self.ol, carrier_amplitude=.3)
        rf.dac_tiles[2].StartUp.assert_not_called()
        self.assertEqual(self.ol.pdh_control.read(8)&3, 0)

    def test_start_only_new_tile_when_needed(self):
        rf=self.ol.usp_rf_data_converter_0
        rf.IPStatus['DACTileStatus'][2]['TileState']=0
        pdh.configure(self.ol)
        rf.dac_tiles[2].StartUp.assert_called_once()
        for tile in rf.dac_tiles[:2]:
            tile.StartUp.assert_not_called()

    def test_bypass_ignores_shared_fine_scale_flag(self):
        pdh.configure(self.ol)
        tiles = self.ol.usp_rf_data_converter_0.dac_tiles
        tiles[0].blocks[0].MixerSettings = {'Freq':77.0, 'FineMixerScale':0}
        self.assertEqual(tiles[2].blocks[0].MixerSettings['FineMixerScale'], 0)
        pdh.set_levels(self.ol)

    def test_wrong_mode_rejected_before_output_writes(self):
        pdh.configure(self.ol)
        source = self.ol.usp_rf_data_converter_0.dac_tiles[2].blocks[0]
        source.settings['MixerType'] = 2
        self.ol.pdh_amplitudes.writes.clear()
        with self.assertRaisesRegex(ValueError, 'coarse R2R bypass'):
            pdh.set_levels(self.ol)
        self.assertEqual(self.ol.pdh_amplitudes.writes, [])

    def test_old_hwh_rejected_before_any_writes(self):
        del self.ol.pdh_carrier_frequency
        with self.assertRaisesRegex(ValueError, "absent from the HWH"):
            pdh.configure(self.ol)
        self.assertEqual(self.ol.pdh_control.writes, [])

    def test_old_bitstream_rejected_before_any_writes(self):
        self.ol.pdh_version.values[0]=0x50444801
        with self.assertRaisesRegex(ValueError, 'matching PDH bitstream'):
            pdh.configure(self.ol)
        self.assertEqual(self.ol.pdh_control.writes, [])

    def test_phase_change_preserves_amplitudes_and_nco_phase(self):
        pdh.configure(self.ol,carrier_amplitude=.5,sideband_amplitude=.1,reference_amplitude=.5)
        source=self.ol.usp_rf_data_converter_0.dac_tiles[2].blocks[0]
        source.ResetNCOPhase.reset_mock(); source.UpdateEvent.reset_mock()
        previous=self.ol.pdh_amplitudes.read(0)
        for phase in (37,179,-92,720):
            result=pdh.set_reference_phase(self.ol,phase)
            self.assertEqual(self.ol.pdh_amplitudes.read(0),previous)
            delta=(result['reference_phase_deg']-phase+180)%360-180
            self.assertLess(abs(delta),.004)
            self.assertLess(abs(result['reference_amplitude']-.5),.0001)
        source.ResetNCOPhase.assert_not_called(); source.UpdateEvent.assert_not_called()

    def test_bad_amplitudes_rejected_before_any_writes(self):
        for carrier,sideband in ((.8,.3),(-.1,.2),(float('nan'),.1)):
            with self.assertRaises(ValueError):
                pdh.configure(self.ol,carrier_amplitude=carrier,sideband_amplitude=sideband)
        self.assertEqual(self.ol.pdh_control.writes,[])

    def test_missing_rfdc_driver_rejected_before_any_writes(self):
        self.ol.usp_rf_data_converter_0 = SimpleNamespace()
        for operation in (pdh.configure, pdh.set_levels):
            with self.subTest(operation=operation.__name__):
                with self.assertRaisesRegex(RuntimeError, 'download=False'):
                    operation(self.ol)
        self.assertEqual(self.ol.pdh_control.writes,[])
        self.assertEqual(self.ol.pdh_amplitudes.writes,[])

    def test_default_ratio_and_explicit_override(self):
        pdh.configure(self.ol)
        self.assertEqual(self.ol.pdh_amplitudes.read(0),0)
        result=pdh.set_levels(self.ol)
        self.assertAlmostEqual(result['carrier_amplitude'],.55,places=4)
        self.assertLess(abs(result['sideband_amplitude']/result['carrier_amplitude']-pdh.DEFAULT_SIDEBAND_RATIO),.0001)
        result=pdh.set_levels(self.ol,carrier_amplitude=.2,sideband_amplitude=0)
        self.assertEqual(result['sideband_amplitude'],0)

    def test_mute_and_fault_reporting(self):
        pdh.configure(self.ol,carrier_amplitude=.5)
        result=pdh.stop(self.ol)
        self.assertFalse(result['sum_enabled']); self.assertFalse(result['reference_enabled'])
        self.ol.pdh_control.values[8]|=16
        with self.assertRaisesRegex(RuntimeError,'sticky fault'):
            pdh.set_levels(self.ol,carrier_amplitude=.5,sideband_amplitude=0,reference_amplitude=.5)


if __name__=='__main__':
    unittest.main()
