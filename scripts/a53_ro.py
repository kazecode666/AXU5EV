"""Offline only. Run with Vitis 2026.1 -s scripts/a53_ro.py."""
from pathlib import Path
import hashlib, json, re, os, sys
import vitis

if sys.flags.optimize:
    raise RuntimeError("Run without -O to enable verification")

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root/'scripts'))
from eth01_lwip_overlay import prepare

e3 = 'E3_CANDIDATE' in os.environ
e4 = 'E4_CANDIDATE' in os.environ
independent = e3 or e4
e2 = 'E2_RUN' in os.environ or independent
if e4:
    from e4_pair import hardware, make_bsp, hashes, binaries
    assert not e3 and 'E2_RUN' not in os.environ
    candidate = Path(os.environ['E4_CANDIDATE']).resolve()
    profile = hardware(candidate)
    import subprocess
    # Documentation and Qt commits must not change the identity compiled
    # into either ELF. Check the complete firmware/build inputs at that SHA.
    inputs = ['firmware/a53_ro', 'firmware/r5/motor_control', 'firmware/r5/ethernet',
              'generated/experiment/e4_07', 'scripts/a53_ro.py', 'scripts/e4_pair.py',
              'scripts/e4_params.py', 'scripts/motor_control_build.py', 'simulation/MotorControl/params.py']
    source_id = subprocess.check_output(['git', 'log', '-1', '--format=%H', '--', *inputs],
                                        cwd=root, text=True).strip()
    assert re.fullmatch('[0-9a-f]{40}', source_id)
    subprocess.run(['git', 'diff', '--quiet', source_id, '--', *inputs], cwd=root, check=True)
elif e3:
    from e3_pair import NAMES, hardware, make_bsp, hashes, binaries
    candidate = Path(os.environ['E3_CANDIDATE']).resolve()
    profile = hardware(candidate)
    assert 'E3_RUN' in os.environ and 'E2_RUN' not in os.environ
baseline = Path(os.environ.get('E2_BASE', root)).resolve() if e2 else root
base = baseline/'.runtime/MotorProtection/Drive/MBDL4_CONTROL'
ws = baseline/'.runtime/a99/vitis'
if independent:
    ws = candidate/'platform'
    ws.mkdir(exist_ok=True)
elif e2:
    assert (ws/'dual/export/.buildstatus').is_file(), 'Build the matching ro8 platform first'
else:
    ws.mkdir(parents=True, exist_ok=True)
xsa = (candidate if independent else base)/'hardware/ax04b_an706.xsa'
if not independent:
    assert hashlib.sha256(xsa.read_bytes()).hexdigest() == '5050ced35870b5d85a286f400b26c97a50327b39b3cc7cac6695bc8726f7bc58'
client = vitis.create_client()
try:
    tag = os.environ['E4_RUN'] if e4 else os.environ['E3_RUN'] if e3 else os.environ['E2_RUN'] if e2 else os.environ.get('RO_RUN', 'candidate')
    assert tag.isalnum()
    apps = candidate/tag if independent else root/'.runtime/e2'/tag if e2 else ws.parent/tag
    built = (ws/'dual/export/.buildstatus').exists()
    if built:
        apps.mkdir(parents=True)
    client.set_workspace(str(apps if built else ws))
    client.add_embedded_sw_repo(level='LOCAL', path=str(prepare(root, ws.parent, deferred_gem=True)))
    if not built and (ws/'dual').exists():
        raise RuntimeError('Incomplete dual platform, preserve workspace for diagnosis')
    if not built:
        platform = client.create_platform_component(name='dual', hw_design=str(xsa),
            cpu='psu_cortexr5_0', os='standalone', domain_name='rt',
            generate_dtb=False, compiler='gcc', no_boot_bsp=False, fsbl_target='psu_cortexa53_0')
        domain = platform.add_domain(cpu='psu_cortexa53_0', os='standalone', name='net')
        domain.set_lib('lwip220')
        for option,value in dict(tcp_wnd='8192',no_sys_no_timers='false',
                                 n_rx_descriptors='16',n_tx_descriptors='16').items():
            domain.set_config(option='lib',param='lwip220_'+option,value=value,lib_name='lwip220')
        if platform.build()!=0:
            raise RuntimeError('platform')
    if not built:
        print('Platform exported. Run again for the applications.')
        sys.exit(0)
    client.add_platform_repos(str(ws/'dual/export'))
    export = ws/'dual/export/dual'
    assert 'export=SUCCESS' in (export.parent/'.buildstatus').read_text()
    assert (export/'hw'/xsa.name).read_bytes() == xsa.read_bytes()
    old = base/'vitis/ax04b_realtime'
    src = root/'firmware/r5/motor_control'
    ro = root/'firmware/a53_ro'
    os.environ['MOTOR_CONTROL_CONFIG'] = str(src/'build_config.mbdl4.json')
    os.environ['MOTOR_CONTROL_AN706_CANDIDATE'] = str(base)
    from motor_control_build import ax04b_sources, GENERATED_R5
    package = candidate/'package25b' if e4 else None
    sources = ax04b_sources(package)
    if e4:
        from e4_params import ERT as GENERATED_R5
    else:
        assert (old/'motor_params.h').read_bytes() == (GENERATED_R5/'motor_params.h').read_bytes()
        assert '#define MC_TRIP_READY 0' in (GENERATED_R5/'motor_params.h').read_text()
    bsp = old/'ax04b_bsp.h'
    assert '0x4158520dU' in bsp.read_text()
    assert '0x4059U' in bsp.read_text() and '121U' in bsp.read_text()
    launch = json.loads((old/'_ide/launch.json').read_text())
    entry = launch['configurations'][0]
    entry['name'] = 'MBDL4_E2_Manual' if e2 else 'MBDL4_A53_RO_Manual'
    if independent:
        bsp = make_bsp(bsp, apps, profile)
        (apps/'hardware.json').write_text(json.dumps(hashes(candidate/'hardware'), indent=2))
        entry['name'] = 'MBDL4_E4_Unified_Manual' if e4 else f'MBDL4_E3_{NAMES[profile].upper()}_Manual'
    setup = entry['targetSetup']
    if independent:
        assert not setup['programDevice'] and len(launch['configurations']) == 1
        setup['bitstreamFile'] = '${workspaceFolder}/network/_ide/bitstream/ax04b_an706.bit'
    setup['zuInitialization']['usingFSBL']['fsblFile'] = (export/'sw/boot/fsbl.elf').as_posix()
    template = setup['downloadElf'][0]
    setup['downloadElf'] = []
    for domain_name, name in [('rt','control'), ('net','network')]:
        app = client.create_app_component(name=name,platform=str(export/'dual.xpfm'),
            domain=domain_name,template='empty_application')
        flags = ('-DAX05A_ONLINE=1 -DMOTOR_CONTROL_AN706=1 '
                 '-DMOTOR_CONTROL_AN706_NOMINAL=1 -DMBDL4_CONTROL=1 -DMOTOR_CONTROL_AN706_UNIFIED=1')
        link = f'-Wl,-Map={name}.map'
        files = [ro/'link_ro.h']
        if e2:
            flags += ' -DE2_DUAL'
            if e4:
                flags += f' -DE4_CONTROL=1 -DE4_SOURCE_GIT={source_id}'
            elif e3:
                flags += f' -DE3_PROFILE={profile}'
            if name == 'control':
                files.append(ro/'e2_service.inc')
            else:
                files += [ro/'e2_proxy.inc', src/'ax04b/ax05a_parse.h']
        if name == 'control':
            cpu = 'psu_cortexr5_0'
            files += [bsp, ro/'publish.c']
            if e4:
                files.append(package/'motor_params.h')
            files += [f for f in sources if f.parent in (GENERATED_R5, src/'ax04b')]
            flags += ' -DRO_CONTROL -mcpu=cortex-r5 -mfpu=vfpv3-d16 -mfloat-abi=hard -fno-fast-math -ffp-contract=off'
        else:
            cpu = 'psu_cortexa53_0'
            files += [ro/'network.c', ro/'gem_irq.inc', ro/'reader.inc']
            files += [f for f in sources if f.name in ('motor_params.h','ax05a_online.h','ax04b_registers.h')
                      or f.name.startswith(('eth_', 'motor_control_ethernet.'))]
            flags += ' -DRO_NETWORK -DMOTOR_CONTROL_ETHERNET=1'
            link += ' -Wl,--wrap=outbyte'
        if e4:
            originals = [f.relative_to(root).as_posix() for f in files
                         if f != bsp and f.name != 'motor_params.h']
            (apps/(name+'_sources.json')).write_text(json.dumps(originals, indent=2))
        elif e3:
            originals = [f.relative_to(root).as_posix() for f in files if f != bsp]
            (apps/(name+'_sources.json')).write_text(json.dumps(originals, indent=2))
        for f in files:
            app.import_files(from_loc=str(f.parent),files=[f.name])
        app.set_app_config(key='USER_COMPILE_OPTIMIZATION_LEVEL',values='-O2')
        app.set_app_config(key='USER_COMPILE_OTHER_FLAGS',values=flags)
        app.set_app_config(key='USER_LINK_LIBRARIES',values=['m'])
        app.set_app_config(key='USER_LINK_OTHER_FLAGS',values=link)
        ld = app.get_ld_script()
        ld.set_stack_size('0x10000')
        ld.set_heap_size('0x40000')
        script = apps/name/'src/lscript.ld'
        text = script.read_text()
        if name == 'control':
            text = text.replace('_IRQ_STACK_SIZE : 1024;', '_IRQ_STACK_SIZE : 0x4000;')
            region, origin = 'psu_r5_ddr_0_memory_0', '0x100000'
        else:
            region, origin = 'psu_ddr_0_memory_0', '0x10000000'
        text, count = re.subn(region+r' : ORIGIN = .+',region+' : ORIGIN = '+origin+', LENGTH = 0xFF00000',text)
        assert count == 1
        script.write_text(text)
        if app.build()!=0:
            raise RuntimeError(name)
        setup['downloadElf'].append(dict(template, core=cpu,
            elfFile=template['elfFile'].replace('ax04b_realtime',name)))
    if independent:
        (apps/'binaries.json').write_text(json.dumps(binaries(candidate, apps), indent=2))
    if e4:
        # Copy only the local cable selection. Both launch entries use the
        # new platform's FSBL, the new workspace BIT and the two new ELFs.
        setup_auto = dict(setup, programDevice=True)
        prior = baseline/'.runtime/e4/d3/app7/network/_ide/launch.json'
        if prior.is_file():
            previous = json.loads(prior.read_bytes())['configurations']
            for config in previous:
                target = config.get('targetSetup', {})
                if target.get('programDevice') and target.get('device'):
                    setup_auto['device'] = target['device']
                    break
        launch['configurations'].insert(0, dict(entry, name='MBDL4_E4_Unified_Auto', targetSetup=setup_auto))
    (apps/'network/_ide/launch.json').write_text(json.dumps(launch,indent=2))
finally:
    vitis.dispose()
