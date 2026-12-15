"""Collect immutable T11 review files. Run from any directory after build."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import zipfile

here = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument('kind', choices=['scope', 'motor'])
parser.add_argument('source', type=Path)
parser.add_argument('destination', type=Path)
args = parser.parse_args()
scope = args.kind == 'scope'
src = args.source
base = src if scope else src / 'hardware'
stem = 'PWM_TEST' if scope else 'ax04b_an706'
bit, ltx, xsa = [base / (stem + suffix) for suffix in ('.bit', '.ltx', '.xsa')]
files = [bit, ltx, xsa]
with zipfile.ZipFile(xsa) as archive:
    bits = [n for n in archive.namelist() if n.endswith('.bit')]
    if len(bits) != 1 or archive.read(bits[0]) != bit.read_bytes():
        raise ValueError('embedded bitstream differs')
if scope:
    folder = here.parents[2] / 'hardware/axu5ev/pwm_test'
    files += [folder / 'scope_console.tcl', folder / 'README.md',
              base / 'sta.rpt', base / 'io.rpt', base / 'drc.rpt']
    probes = ltx.read_text(encoding='utf8')
    if not all(name in probes for name in ('scope_ui', 'scope_command', 'scope_running')):
        raise ValueError('VIO probe mismatch')
else:
    vitis = src / 'vitis'
    files += [vitis / 'ax04b_realtime/build/ax04b_realtime.elf',
              vitis / 'ax04b_platform/export/ax04b_platform/sw/boot/fsbl.elf',
              vitis / 'startup_validation.json', base / 'reports/power_hard_inhibit.txt',
              here / 'README.md']
for f in files:
    if not f.is_file() or not f.stat().st_size:
        raise ValueError(f)
out = args.destination
out.mkdir(exist_ok=False, parents=True)
hashes = {}
for f in files:
    target = out / f.name
    shutil.copyfile(f, target)
    hashes[f.name] = hashlib.sha256(target.read_bytes()).hexdigest()
    if hashes[f.name] != hashlib.sha256(f.read_bytes()).hexdigest():
        raise ValueError(f)
manifest = dict(kind=args.kind, board='NOT_RUN', power='NOT_RUN', sha256=hashes)
(out / 'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n', encoding='utf8')
print('T11_PACKAGE_PASS', out)
