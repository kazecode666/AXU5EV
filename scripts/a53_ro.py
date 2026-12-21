"""Offline only. Run with Vitis 2026.1 -s scripts/a53_ro.py."""
from pathlib import Path
import hashlib, json, re, os, sys
import vitis

if sys.flags.optimize:
    raise RuntimeError("Run without -O to enable verification")

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root/'scripts'))
from eth01_lwip_overlay import prepare

e2 = 'E2_RUN' in os.environ
baseline = Path(os.environ.get('E2_BASE', root)).resolve() if e2 else root
base = baseline/'.runtime/MotorProtection/Drive/MBDL4_CONTROL'
ws = baseline/'.runtime/a99/vitis'
if e2:
    assert (ws/'dual/export/.buildstatus').is_file(), 'Build the matching ro8 platform first'
else:
    ws.mkdir(parents=True, exist_ok=True)
xsa = base/'hardware/ax04b_an706.xsa'
assert hashlib.sha256(xsa.read_bytes()).hexdigest() == '5050ced35870b5d85a286f400b26c97a50327b39b3cc7cac6695bc8726f7bc58'
client = vitis.create_client()
try:
    tag = os.environ['E2_RUN'] if e2 else os.environ.get('RO_RUN', 'candidate')
    assert tag.isalnum()
    apps = root/'.runtime/e2'/tag if e2 else ws.parent/tag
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
        print('Platform exported. Run again with a fresh RO_RUN for the applications.')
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
    sources = ax04b_sources()
    assert (old/'motor_params.h').read_bytes() == (GENERATED_R5/'motor_params.h').read_bytes()
    bsp = old/'ax04b_bsp.h'
    assert '0x4158520dU' in bsp.read_text()
    assert '0x4059U' in bsp.read_text() and '121U' in bsp.read_text()
    assert '#define MC_TRIP_READY 0' in (GENERATED_R5/'motor_params.h').read_text()
    launch = json.loads((old/'_ide/launch.json').read_text())
    entry = launch['configurations'][0]
    entry['name'] = 'MBDL4_E2_Manual' if e2 else 'MBDL4_A53_RO_Manual'
    setup = entry['targetSetup']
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
            if name == 'control':
                files.append(ro/'e2_service.inc')
            else:
                files += [ro/'e2_proxy.inc', src/'ax04b/ax05a_parse.h']
        if name == 'control':
            cpu = 'psu_cortexr5_0'
            files += [bsp, ro/'publish.c']
            files += [f for f in sources if f.parent in (GENERATED_R5, src/'ax04b')]
            flags += ' -DRO_CONTROL -mcpu=cortex-r5 -mfpu=vfpv3-d16 -mfloat-abi=hard -fno-fast-math -ffp-contract=off'
        else:
            cpu = 'psu_cortexa53_0'
            files += [ro/'network.c', ro/'gem_irq.inc', ro/'reader.inc']
            files += [f for f in sources if f.name in ('motor_params.h','ax05a_online.h','ax04b_registers.h')
                      or f.name.startswith(('eth_', 'motor_control_ethernet.'))]
            flags += ' -DRO_NETWORK -DMOTOR_CONTROL_ETHERNET=1'
            link += ' -Wl,--wrap=outbyte'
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
    (apps/'network/_ide/launch.json').write_text(json.dumps(launch,indent=2))
finally:
    vitis.dispose()
