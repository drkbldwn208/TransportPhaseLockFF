"""Verify the pump controls and DMA5 recorder in a generated PYNQ handoff."""
from pathlib import Path
import sys
from xml.etree import ElementTree

root = Path(__file__).resolve().parents[1]
path = Path(sys.argv[1]) if len(sys.argv) > 1 else root / 'pynq_overlays/latest/TransportPhaseLockFF.hwh'
hwh = ElementTree.parse(path)
blocks = {m.get('FULLNAME').lstrip('/'): m for m in hwh.findall('.//MODULE')}


def check_parameters(name, **expected):
    values = {v.get('NAME'): v.get('VALUE') for v in blocks[name].findall('PARAMETERS/PARAMETER')}
    for key, value in expected.items():
        assert int(values[key], 0) == value, (name, key, values[key])


def connected(*ports):
    wires = []
    for port in ports:
        block, pin = port.split('.')
        module = blocks[block]
        signal = module.find(f'PORTS/PORT[@NAME="{pin}"]')
        if signal is None:
            bus = module.find(f'BUSINTERFACES/BUSINTERFACE[@NAME="{pin}"]')
            wires.append(bus.get('BUSNAME'))
        else:
            wires.append(signal.get('SIGNAME'))
    assert wires[0] and len(set(wires)) == 1, (ports, wires)


pd = 'fast_servo_controller_0'
photon = 'photon_counter_contr_0'
mux = 'servo_mux_0'
assert blocks[photon].get('VLNV') == 'xilinx.com:hls:photon_counter_controller:2.0'
assert all(n.startswith(('intensity_cal_', 'intensity_rx_lowpass_'))
           for n in blocks if n.startswith('intensity_'))
offsets = {r.get('NAME'): int(r.find('PROPERTY[@NAME="ADDRESS_OFFSET"]').get('VALUE'), 0)
           for r in blocks[photon].findall('.//REGISTER')}
assert offsets == dict(loop_en=0x10, set_point=0x18, Kp=0x20, Ki=0x28, dac_max_slew=0x30)
check_parameters('axi_gpio_17', C_GPIO_WIDTH=32, C_GPIO2_WIDTH=32, C_IS_DUAL=1)
check_parameters('photon_engage_sync', DEBOUNCE_CYCLES=5)
trigger = hwh.find('EXTERNALPORTS/PORT[@NAME="pmod_photon_engage"]')
assert trigger.get('SIGNAME') == blocks['photon_engage_sync'].find('PORTS/PORT[@NAME="async_pin"]').get('SIGNAME')
connected('photon_engage_sync.event_pulse', mux+'.engage_trigger')
connected('pmod_debounce_sync_0.event_pulse', mux+'.trigger')
connected('axi_gpio_17.gpio_io_o', mux+'.gpio_sel')
connected('axi_gpio_17.gpio2_io_o', mux+'.gpio_dur')
connected('axi_gpio_9.gpio_io_o', mux+'.manual_enable')
connected('axi_gpio_9.gpio2_io_o', mux+'.manual_command')
connected('axi_dma_6.M_AXIS_MM2S', 'dwell_fcw_streamer_32_0.s_axis_cmd')
connected(mux+'.stream_start', 'dwell_fcw_streamer_32_0.start_r')
connected('dwell_fcw_streamer_32_0.active_r', mux+'.stream_active')
connected('dwell_fcw_streamer_32_0.fcw_out', 'setpoint_switch_0.serial_setpoint')
connected('setpoint_switch_0.setpoint_out', mux+'.nominal_request', photon+'.nominal_request')
connected(mux+'.photon_active', photon+'.shot_active')
connected(mux+'.shot_config', photon+'.shot_config')
connected(photon+'.dac_out', mux+'.s_axis')
connected('intensity_rx_lowpass_0.filtered_i', pd+'.adc_bus')
connected(mux+'.pd_request', pd+'.set_point')
connected(pd+'.dac_out', mux+'.dac_command_1', photon+'.pd_dac')
connected(mux+'.dac_command_muxed', 'sync_axis_power_mod_0.sync_in')
print('PASS pump path, HLS control offsets, manual override, DMA6 and independent engagement')

tap = 'transport_phase_capture_0'
check_parameters('transport_phase_control', C_IS_DUAL=1, C_ALL_OUTPUTS=1, C_ALL_INPUTS_2=1,
                 C_GPIO_WIDTH=32, C_GPIO2_WIDTH=32)
check_parameters('transport_phase_fifo', FIFO_DEPTH=512, HAS_TKEEP=1, HAS_TLAST=1, IS_ACLK_ASYNC=0)
check_parameters('axi_dma_5', C_INCLUDE_MM2S=0, C_INCLUDE_S2MM=1, C_INCLUDE_SG=0, C_SG_LENGTH_WIDTH=26,
                 C_S_AXIS_S2MM_TDATA_WIDTH=32, C_M_AXI_S2MM_DATA_WIDTH=128)
check_parameters('axi_dma_7', C_INCLUDE_MM2S=1)
connected('transport_arm_0.start', tap+'.trigger')
connected('ErrorSignal_Wrapper_0.error_signal_out', 'PIController_Wrapper_0.error_signal_unfolded', tap+'.error_in')
connected('transport_phase_control.gpio_io_o', tap+'.control')
connected('transport_phase_control.gpio2_io_i', tap+'.status')
connected(tap+'.m_axis', 'transport_phase_fifo.S_AXIS')
connected('transport_phase_fifo.M_AXIS', 'axi_dma_5.S_AXIS_S2MM')
connected('usp_rf_data_converter_0.clk_adc1', pd+'.ap_clk', photon+'.ap_clk', mux+'.clk',
          'photon_engage_sync.clk', 'transport_arm_0.clk', tap+'.clk', 'transport_phase_control.s_axi_aclk',
          'transport_phase_fifo.s_axis_aclk', 'axi_dma_5.m_axi_s2mm_aclk')
base = {r.get('INSTANCE'): int(r.get('BASEVALUE'), 0) for r in hwh.findall('.//MEMRANGE')}
assert base['axi_dma_5'] == 0xA0040000 and base['transport_phase_control'] == 0xA0580000
assert base[photon] == 0xB0050000
print('PASS PI tap, accepted trigger, clocks, FIFO, DMA5 and CPU addresses')
