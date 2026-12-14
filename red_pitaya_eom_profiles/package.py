"""Verify the RP addresses, sign-off reports and files before sealing a PYNQ ZIP."""
from pathlib import Path
from hashlib import sha256
import csv
import json
import re
import shutil
import xml.etree.ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

root = Path(__file__).resolve().parent
analysis = root.parent / 'ILAData/eom_controller_20261213'
overlay = root / 'overlay'
bit = overlay / 'eom_profiles.bit'
assert b'7z010clg400' in bit.read_bytes()[:512] and bit.stat().st_size > 2_000_000
assert 'All user specified timing constraints are met' in (overlay/'timing_summary.rpt').read_text()
assert re.search(r'nets with routing errors\.+ : +0 +:', (overlay/'route.rpt').read_text())
assert 'clkout1_buf_replica' not in (overlay/'drc.rpt').read_text()
assert bit.stat().st_mtime >= max(f.stat().st_mtime for f in (root/'rtl').iterdir())

# Compare both routing corners against the existing IN1/OUT1 loop FRA.
# The stock board constraints contain no set_output_delay for the 18 DAC pins.
# A changed clock tree can move all data pins away from the DAC strobe.
with (root / 'validation/loop_fra_pin_delays.csv').open() as stream:
    prior = {r['pin']:(float(r['slow_rising_ns']),float(r['fast_rising_ns'])) for r in csv.DictReader(stream)}
checked = set()
for line in (overlay/'pin_timing.rpt').read_text().splitlines():
    if 'ODDR (IO)' in line:
        fields = line.split('|')
        pin = fields[1].strip()
        slow,fast = (float(fields[i].split()[0]) for i in [4,6])
        assert max(abs(slow-prior[pin][0]),abs(fast-prior[pin][1])) < .025, pin
        checked.add(pin)
assert len(checked) == 18
hw = ET.parse(bit.with_suffix('.hwh'))
assert hw.find('SYSTEMINFO').get('DEVICE') == '7z010'
addresses = {r.get('INSTANCE'):int(r.get('BASEVALUE'),0) for r in hw.iter('MEMRANGE')}
for gpio_index,ip in enumerate(('fra_tone', 'fra_capture', 'fra_length', 'falc_control')):
    assert addresses[ip] == 0x40000000 + gpio_index * 0x10000
assert addresses['fra_dma'] == 0x40400000

def param(ip, name):
    module = hw.find(f".//MODULE[@INSTANCE='{ip}']")
    return int(module.find(f".//PARAMETER[@NAME='{name}']").get('VALUE'),0)

for name,n in [('C_GPIO_WIDTH',4),('C_ALL_OUTPUTS',1),('C_GPIO2_WIDTH',16),('C_ALL_INPUTS_2',1),('C_DOUT_DEFAULT',0)]:
    assert param('falc_control',name) == n
assert param('fra_dma','C_SG_LENGTH_WIDTH') == 26
results = json.loads((root/'validation/rtl_checks.json').read_text())
assert set(results) == {'balanced','low','upper'}
for result in results.values():
    assert result['max_rtl_complex_error'] < 5.e-5 and result['tones'] == 214

# Keep the commissioning plots and the PDF next to the notebook in both places.
guide = root / 'commissioning'
guide.mkdir(exist_ok=True)
for name in ('beat_target.png','beat_target.csv','trial_gain.png','limits.csv','predictions.csv','rp_check.csv'):
    shutil.copyfile(analysis/'falc_trials'/name, guide/name)
content = (analysis/'falc_trials/README.md').read_text()
content = content.replace(' · [Calculation and RTL coefficient check](trial_gain.py)','')
(guide/'README.md').write_text(content)
shutil.copyfile(analysis/'physical_note/eom_response.pdf', root/'eom_response.pdf')

files = [root/f for f in ['EOM_profiles.ipynb','README.md','beat_metrics.py','eom_response.pdf']]
for folder in (overlay,guide,root/'validation',root/'eom_profiles'):
    files += sorted(f for f in folder.iterdir() if f.is_file() and not f.name.startswith('.'))
archive = root/'EOM_profiles_125_14_v1_1_PYNQ.zip'
manifest = ''
with ZipFile(archive, 'w', compression=ZIP_DEFLATED) as z:
    for f in files:
        name = f.relative_to(root).as_posix()
        z.write(f, name)
        manifest += f'{sha256(f.read_bytes()).hexdigest()}  {name}\n'
    z.writestr('SHA256SUMS', manifest)
with ZipFile(archive) as z:
    assert z.testzip() is None
    for f in files:
        assert z.read(f.relative_to(root).as_posix()) == f.read_bytes()
print(archive.name,sha256(archive.read_bytes()).hexdigest())
print('Verified',len(files),'files in ZIP')
