"""Check the recorder addition against the saved B0 design; protect other paths."""
from pathlib import Path
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / 'build/LASER_IQ_CAPTURE'
BASE = PACKAGE / 'baseline'
ADDED = {'laser_iq_control', 'laser_iq_dma', 'laser_iq_fifo', 'laser_iq_capture_0'}
PLLS = {'laser_pll_0', 'laser_pll_1'}


def without_generated_names(value):
    if isinstance(value, dict):
        return {k: without_generated_names(v) for k, v in value.items()
                if k not in ('xci_name', 'xci_path')}
    if isinstance(value, list):
        return [without_generated_names(v) for v in value]
    return value


def check():
    hashes = json.loads((BASE / 'protected_source_hashes.json').read_text())
    for name, expected in hashes.items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == expected, name
    old = json.loads((BASE / 'design_1.bd').read_text())['design']
    new = json.loads((ROOT / 'TransportPhaseLockFF.srcs/sources_1/bd/design_1/design_1.bd').read_text())['design']
    assert set(new['components']) - set(old['components']) == ADDED
    assert set(old['components']) <= set(new['components'])
    for name, before in old['components'].items():
        after = new['components'][name]
        assert before.get('vlnv') == after.get('vlnv'), name
        a, b = dict(before.get('parameters', {})), dict(after.get('parameters', {}))
        allowed = {'pll_extension_axi': ('NUM_MI', '29', '31'),
                   'smartconnect_0': ('NUM_SI', '10', '11')}
        if name in allowed:
            key, initial, final = allowed[name]
            assert a.pop(key)['value'] == initial
            assert b.pop(key)['value'] == final
        assert a == b, ('Peripheral configuration changed', name)
        # Vivado regenerates the extension's internal crossbar for its two new
        # master slots. Existing external connections/addresses are checked below.
        if 'components' in before and name != 'pll_extension_axi':
            for section in ('components', 'nets', 'interface_nets', 'ports', 'interface_ports'):
                assert without_generated_names(before.get(section)) == without_generated_names(after.get(section)), (name, section)
    for section in ('ports', 'interface_ports'):
        assert old.get(section) == new.get(section), section
    for section, key in [('nets', 'ports'), ('interface_nets', 'interface_ports')]:
        original = {frozenset(n[key]) for n in old[section].values()}
        original_pins = set().union(*original)
        current = {frozenset(set(n[key]) & original_pins) for n in new[section].values()}
        current.discard(frozenset())
        assert original == current, ('Existing connections changed', section, original-current, current-original)
    for master, entry in old['addressing'].items():
        for space, value in entry['address_spaces'].items():
            for name, segment in value['segments'].items():
                assert new['addressing'][master]['address_spaces'][space]['segments'][name] == segment, name
    nets = [set(n['ports']) for n in new['nets'].values()]
    for index in (0, 1):
        for output, input_ in [('monitor_i', f'i{index}'), ('monitor_q', f'q{index}'), ('monitor_valid', f'valid{index}')]:
            assert any({f'laser_pll_{index}/{output}', f'laser_iq_capture_0/{input_}'} <= n for n in nets)
    interfaces = [set(n['interface_ports']) for n in new['interface_nets'].values()]
    for a, b in [('laser_iq_capture_0/m_axis', 'laser_iq_fifo/S_AXIS'),
                 ('laser_iq_fifo/M_AXIS', 'laser_iq_dma/S_AXIS_S2MM'),
                 ('laser_iq_dma/M_AXI_S2MM', 'smartconnect_0/S10_AXI')]:
        assert {a, b} in interfaces, (a, b)
    addresses = new['addressing']['/zynq_ultra_ps_e_0']['address_spaces']['Data']['segments']
    for block, address in [('laser_iq_control/S_AXI/Reg', 0xA0560000),
                           ('laser_iq_dma/S_AXI_LITE/Reg', 0xA0570000)]:
        segment = next(v for v in addresses.values() if v['address_block'] == '/' + block)
        assert int(segment['offset'], 16) == address
    result = dict(status='pass', protected_source_files=len(hashes),
                  added_cells=sorted(ADDED), existing_addresses_unchanged=True,
                  existing_connections_unchanged=True, converter_parameters_unchanged=True)
    (PACKAGE/'preservation_check.json').write_text(json.dumps(result, indent=2)+'\n')
    print('PASS: recorder preservation', json.dumps(result))


if __name__ == '__main__':
    check()
