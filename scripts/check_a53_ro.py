"""Check the paired ELF files and manual launch without a target."""
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
run = root/'.runtime/a99'/sys.argv[1]
platform = run.parent/'vitis/dual/export/dual'
base = root/'.runtime/MotorProtection/Drive/MBDL4_CONTROL'
gnu = Path('E:/AMDDesignTools/2026.1/gnu')
a53 = gnu/'aarch64/nt/aarch64-none/bin/aarch64-none-elf'
r5 = gnu/'armr5/nt/gcc-arm-none-eabi/bin/armr5-none-eabi'


def inspect(tool, command, elf, *options):
    return subprocess.check_output([f'{tool}-{command}.exe', *options, elf], text=True)


def check(name, tool, machine, entry, regions, required, forbidden):
    folder = run/name/'build'
    elf = folder/(name+'.elf')
    header = inspect(tool, 'readelf', elf, '-hlW')
    assert re.search(r'Machine:\s+' + machine + r'\s', header)
    assert int(re.search(r'Entry point address:\s+(\w+)', header)[1], 16) == entry
    loads = [line.split() for line in header.splitlines() if line.strip().startswith('LOAD')]
    assert len(loads) == len(regions)
    for segment, (lo, hi) in zip(loads, regions):
        va, pa, size = (int(segment[i], 16) for i in (2, 3, 5))
        assert va == pa == lo and 0 < size <= hi-lo and hi <= 0x20000000
        print(name, hex(lo), hex(pa+size))
    mapping = (folder/(name+'.map')).read_text(errors='replace')
    symbols = inspect(tool, 'nm', elf, '-S')
    names = {line.split()[-1] for line in symbols.splitlines() if line.strip()}
    for item in required:
        assert item in names and item in mapping, item
    assert not names.intersection(forbidden)
    if tool == a53:
        assert re.search(r'^0*10600000 0*200000 B emac_bd_space$', symbols, re.M)
    else:
        assert re.search(r'^0*4000 A _IRQ_STACK_SIZE$', symbols, re.M)
        assert not any(n.startswith(('XEmacPs_', 'lwip_', 'tcp_')) for n in names)
        main = inspect(tool, 'objdump', elf, '--disassemble=main')
        assert '<ro_publish>' in main and 'inbyte' not in main
    print(machine, hex(entry), sha256(elf.read_bytes()).hexdigest())


if sys.flags.optimize:
    raise RuntimeError("Run without -O to enable verification")
assert 'export=SUCCESS' in (platform.parent/'.buildstatus').read_text()
for suffix in ('xsa', 'bit'):
    file = 'ax04b_an706.' + suffix
    folder = platform/'hw' if suffix == 'xsa' else platform/'hw/sdt'
    assert (base/'hardware'/file).read_bytes() == (folder/file).read_bytes()
fsbl = platform/'sw/boot/fsbl.elf'
assert 'XFsbl_Exit' in inspect(a53, 'nm', fsbl)
launch = json.loads((run/'network/_ide/launch.json').read_text())['configurations'][0]
setup = launch['targetSetup']
assert launch['name'] == 'MBDL4_A53_RO_Manual' and setup['enableRPUSplitMode']
assert setup['zuInitialization']['usingFSBL']['fsblFile'] == fsbl.as_posix()
assert [i['core'] for i in setup['downloadElf']] == ['psu_cortexr5_0', 'psu_cortexa53_0']
for item, name in zip(setup['downloadElf'], ('control', 'network')):
    assert item['stopAtEntry'] and item['elfFile'] == '$'+'{workspaceFolder}/'+name+'/build/'+name+'.elf'
net = {'lwip_init', 'MotorControlGemConnect', 'motor_control_reply', 'XEmacPs_IntrHandler',
       'phy_setup_emacps', 'tcp_listen_with_backlog', 'motor_control_net_start', 'emac_bd_space'}
rt = {'PL_Frame_IRQ', 'ax04b_model_run', 'ro_publish', 'Xil_SetMPURegion'}
check('network', a53, 'AArch64', 0x10000000,
      [(0x10000000, 0x10200000), (0x10200000, 0x1ff00000)], net, rt)
check('control', r5, 'ARM', 0x3c, [(0, 0x10000), (0x100000, 0x10000000)], rt, net)
print('PASS')
