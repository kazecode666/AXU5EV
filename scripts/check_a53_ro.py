"""Check the paired ELF files and launch settings without a target."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
e3 = sys.argv[1] == '--e3'
e4 = sys.argv[1] == '--e4'
e2 = sys.argv[1] == '--e2' or e3 or e4
baseline = Path(os.environ.get('E2_BASE', root)).resolve() if e2 else root
run = root/'.runtime/e2'/sys.argv[2] if e2 else root/'.runtime/a99'/sys.argv[1]
platform = baseline/'.runtime/a99/vitis/dual/export/dual'
base = baseline/'.runtime/MotorProtection/Drive/MBDL4_CONTROL'
if e3 or e4:
    if e4:
        from e4_pair import hardware, check_apps
    else:
        from e3_pair import hardware, check_apps
    base = Path(sys.argv[2]).resolve()
    profile = hardware(base)
    assert sys.argv[3].isalnum()
    run = base/sys.argv[3]
    platform = base/'platform/dual/export/dual'
gnu = Path(os.environ.get('AMD_2026_1', 'E:/AMDDesignTools/2026.1'))/'gnu'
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
    if e4:
        from e4_pair import source_commit
        revision = source_commit(run).encode()
        binary = elf.read_bytes()
        assert any(revision in binary[int(row[1], 16):int(row[1], 16) + int(row[4], 16)]
                   for row in loads), f"{name} lacks E4 revision in LOAD segments"
        print(name, "loaded commit", revision.decode())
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
        if e3 or e4:
            address = int(re.search(r'^(\w+) 0*4 R ax04b_application_id$', symbols, re.M)[1], 16)
            app_bytes = (0x4534410a if e4 else 0x45334100 + profile).to_bytes(4, 'little')
            found = False
            for segment in loads:
                off, va, _, size = (int(value, 16) for value in segment[1:5])
                if va <= address and address + 4 <= va + size:
                    start = off + address - va
                    found = elf.read_bytes()[start:start+4] == app_bytes
            assert found, 'R5 executable profile mismatch'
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
configs = json.loads((run/'network/_ide/launch.json').read_text())['configurations']
if e4:
    auto, launch = configs
    assert auto['name'] == 'MBDL4_E4_Unified_Auto'
    automatic = auto['targetSetup']
    manual = launch['targetSetup']
    assert automatic == dict(manual, programDevice=True, device=automatic['device'])
    assert not automatic['partialBitstream'] and not automatic['skipRevisionCheck']
    assert all(item['resetProcessor'] for item in automatic['downloadElf'])
    print('E4 Auto + Manual, matched BIT, FSBL and ELF paths')
else:
    if e3:
        assert len(configs) == 1
    launch = configs[0]
setup = launch['targetSetup']
assert setup['enableRPUSplitMode']
if e3 or e4:
    check_apps(base, run, profile, launch)
else:
    assert launch['name'] == ('MBDL4_E2_Manual' if e2 else 'MBDL4_A53_RO_Manual')
# Vitis can rewrite separators when saving an otherwise unchanged launch.
assert Path(setup['zuInitialization']['usingFSBL']['fsblFile']).resolve(strict=True) == fsbl.resolve(strict=True)
assert [i['core'] for i in setup['downloadElf']] == ['psu_cortexr5_0', 'psu_cortexa53_0']
for item, name in zip(setup['downloadElf'], ('control', 'network')):
    assert item['stopAtEntry'] and item['elfFile'] == '$'+'{workspaceFolder}/'+name+'/build/'+name+'.elf'
net = {'lwip_init', 'MotorControlGemConnect', 'motor_control_reply', 'XEmacPs_IntrHandler',
       'phy_setup_emacps', 'tcp_listen_with_backlog', 'motor_control_net_start', 'emac_bd_space'}
rt = {'PL_Frame_IRQ', 'ax04b_model_run', 'ro_publish', 'Xil_SetMPURegion'}
if e2:
    net.update({'e2_exchange', 'e2_stop_line'})
    rt.update({'ax05a_submit', 'ax05a_trace_poll', 'ax05a_trace_read', 'ax05a_an706_configure'})
    assert not setup['programDevice'] and setup['resetSystem']
    init = setup['zuInitialization']
    assert init['usingFSBL']['initWithFSBL'] and not init['usingPsuInit']['runPsuInit']
    assert init['usingFSBL']['fsblExitSymbol'] == 'XFsbl_Exit'
    if e3 or e4:
        rt.add('e4_status' if e4 else 'e3_request')
        assert setup['bitstreamFile'].replace(chr(92), '/') == (
            '${workspaceFolder}/network/_ide/bitstream/ax04b_an706.bit')
    else:
        for suffix, expected in {
            'xsa': '5050ced35870b5d85a286f400b26c97a50327b39b3cc7cac6695bc8726f7bc58',
            'bit': '635b8718f98fda04d255ecf28a4e98b8b5a2a08c87fb699932c1bb6ddeed569a',
            'ltx': 'e2728aee33dd5be23f3b9c306cb2cd8b7bfb4a4ea3d748b6e48c9855a9e5a051',
        }.items():
            data = (base/'hardware'/('ax04b_an706.' + suffix)).read_bytes()
            assert sha256(data).hexdigest() == expected
            if suffix == 'bit':
                assert (run/'network/_ide/bitstream/ax04b_an706.bit').read_bytes() == data
        assert sha256(fsbl.read_bytes()).hexdigest() == 'd691478b5852c6ff559ff7e6dc65ef267e6ad997d3f11dc1f13e1be60d15d64b'
        assert b'mbdl4-e2-1' in (run/'network/build/network.elf').read_bytes()
    if e4:
        params = (base/'package25b/motor_params.h').read_bytes()
    else:
        params = (root/'generated/experiment/MotorControl/r5/motor_params.h').read_bytes()
        assert b'#define MC_TRIP_READY 0' in params
    for cpu, files in {
        'network': ['network.c', 'reader.inc', 'e2_proxy.inc', 'gem_irq.inc'],
        'control': ['publish.c', 'e2_service.inc'],
    }.items():
        for file in files + ['link_ro.h']:
            assert (run/cpu/file).read_bytes() == (root/'firmware/a53_ro'/file).read_bytes(), file
        assert (run/cpu/'motor_params.h').read_bytes() == params
        assert 'hw=SUCCESS' in (run/cpu/'build/.buildstatus').read_text()
        flags = (run/cpu/'compile_commands.json').read_text()
        assert '-DE2_DUAL' in flags and '-DMC_CURRENT_RESEARCH' not in flags
check('network', a53, 'AArch64', 0x10000000,
      [(0x10000000, 0x10200000), (0x10200000, 0x1ff00000)], net, rt)
check('control', r5, 'ARM', 0x3c, [(0, 0x10000), (0x100000, 0x10000000)], rt, net)
if e4:
    from e4_pair import manifest
    manifest(base, run, profile)
print('PASS')
