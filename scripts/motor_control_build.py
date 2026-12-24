"""Offline motor-control R5 build against an explicit matching XSA. Never connects.

vitis.bat -s scripts/motor_control_build.py
python scripts/motor_control_build.py --check-startup
MOTOR_CONTROL_CONFIG selects a SELFTEST/REAL candidate or a legacy workspace.
"""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import zipfile
from xml.etree import ElementTree
from ax02a_build_r5 import check_startup as passive_startup
from ax03b3_build import initialized_word
from ax02a_build_ttc_characterize import symbols

ROOT=Path(__file__).resolve().parents[1]
C=json.loads(Path(os.environ.get('MOTOR_CONTROL_CONFIG',ROOT/'firmware/r5/motor_control/build_config.json')).read_text(encoding='utf-8-sig'))
PROFILE=C.get('profile','Legacy')
if PROFILE not in ('Legacy','SELFTEST','REAL','AN706'):
    raise ValueError('Motor-control profile must be Legacy, SELFTEST, REAL or AN706')
AX04B=PROFILE!='Legacy'
ETHERNET=C.get('gem3_ethernet',False)
TIMING=C.get('irq_timing',False)
AN706_NOMINAL=C.get('an706_nominal',False)
AN706_UNIFIED=C.get('an706_unified',False)
T11=C.get('t11_preview',False)
MBDL4=C.get('mbdl4_control',False)
if MBDL4 and (T11 or not AN706_UNIFIED):
    raise ValueError('MBDL4 requires dedicated unified hardware')
if T11 and not AN706_UNIFIED:
    raise ValueError('T11 requires AN706 unified feedback')
if AN706_UNIFIED and not AN706_NOMINAL:
    raise ValueError('Unified feedback requires the AN706 nominal no-power configuration')
if AN706_NOMINAL and (PROFILE!='AN706' or not ETHERNET):
    raise ValueError('Nominal current validation requires AN706 GEM3')
if TIMING and (PROFILE!='SELFTEST' or not ETHERNET):
    raise ValueError('IRQ timing requires the GEM3 SELFTEST candidate')
APP='ax04b_realtime' if AX04B else 'motor_control_observer'
PLATFORM='ax04b_platform' if AX04B else 'motor_control_platform'
LAUNCH=C.get('launch','ax04b_realtime_manual' if AX04B else 'motor_control_manual')
APP_ID=int(C['application_id'],0) if AX04B else None
RTL_MODE={'SELFTEST':1,'REAL':2,'AN706':3}
IRQ_STACK_BYTES=0x4000
GENERATED_R5=(ROOT/C['generated_r5']).resolve() if AX04B else None
MODEL_VERSION=C['model_version'] if AX04B else None
AX05A=C.get('online_schema')==1
EXPECTED_APP_ID=0x4158520d if MBDL4 else 0x41585208 if T11 else 0x41585207 if AN706_UNIFIED else (0x41585206 if AN706_NOMINAL else (0x41585205 if ETHERNET else 0x41585204))
if AX05A and (not AX04B or APP_ID!=EXPECTED_APP_ID):
    raise ValueError('Online schema 1 requires the corresponding AX04B application identity')
AX05A_DQ=C.get('dq_extension_id')
if PROFILE=='AN706' and (not AX05A or not ETHERNET or AX05A_DQ!='0x41583501'):
    raise ValueError('AN706 requires the matched GEM3 application and dq observation build')
QEP_DEBUG=C.get('qep_debug',False)
QEP_FEEDBACK=C.get('qep_feedback',False)
if QEP_FEEDBACK and (not QEP_DEBUG or 'qep_platform_workspace' not in C or 'hardware_source' not in C):
    raise ValueError('QEP feedback requires the isolated R01 hardware and platform')
if QEP_DEBUG and (PROFILE!='REAL' or not ETHERNET or not AX05A_DQ):
    raise ValueError('QEP debug requires the no-power REAL GEM3/dq profile')
qep_path=os.environ.get('MOTOR_CONTROL_QEP_CANDIDATE')
if qep_path and not QEP_DEBUG:
    raise ValueError('MOTOR_CONTROL_QEP_CANDIDATE only applies to the QEP debug profile')
# Linked checkouts share the original repository's local candidates.
QEP_ROOT=ROOT
if QEP_DEBUG and (ROOT/'.git').is_file():
    common=subprocess.check_output(
        ['git','rev-parse','--path-format=absolute','--git-common-dir'],cwd=ROOT,text=True).strip()
    QEP_ROOT=Path(common).resolve().parent
QEP_CANDIDATE=None
if QEP_DEBUG:
    QEP_CANDIDATE=(Path(qep_path) if qep_path else QEP_ROOT/Path(C['workspace']).parent).resolve()
    expected='REAL_IO_QEP_DEBUG_R02' if QEP_FEEDBACK else 'REAL_IO_QEP_DEBUG_R01'
    if QEP_CANDIDATE.name!=expected:
        raise ValueError('Use a separate '+expected+' candidate directory')
an706_path=os.environ.get('MOTOR_CONTROL_AN706_CANDIDATE')
if an706_path and PROFILE!='AN706':
    raise ValueError('MOTOR_CONTROL_AN706_CANDIDATE applies only to AN706')
AN706_CANDIDATE=Path(an706_path).resolve() if an706_path else None
if AN706_NOMINAL:
    candidate_name='MBDL4_CONTROL' if MBDL4 else 'T11_MOTOR' if T11 else 'R03_UNIFIED' if AN706_UNIFIED else 'R02_NOMINAL'
    if AN706_CANDIDATE is None or AN706_CANDIDATE.name!=candidate_name:
        raise ValueError('Use a separate '+candidate_name+' candidate directory')
CANDIDATE=QEP_CANDIDATE or AN706_CANDIDATE
WS=CANDIDATE/'vitis' if CANDIDATE else (ROOT/C['workspace']).resolve()
XSA=(CANDIDATE/'hardware'/f'ax04b_{PROFILE.lower()}.xsa' if CANDIDATE else (ROOT/C['xsa']).resolve())
PLATFORM_WS=(QEP_ROOT/C['qep_platform_workspace']).resolve() if QEP_FEEDBACK else WS
if AN706_NOMINAL and not (T11 or MBDL4):
    PLATFORM_WS=CANDIDATE.with_name('R01')/'vitis'
REUSE_PLATFORM=QEP_FEEDBACK or (AN706_NOMINAL and not (T11 or MBDL4))
if AX05A_DQ is not None and (AX05A_DQ!='0x41583501' or not AX05A):
    raise ValueError('AX-05A dq extension requires a new routed hardware bundle')
if ETHERNET and not AX05A_DQ:
    raise ValueError('Motor control with GEM3 requires schema 1 and its PL observations')


def ax04b_reused_hardware(files,prepare):
    """Copy only the explicitly selected PL bundle into the new candidate."""
    source=((QEP_ROOT if QEP_FEEDBACK else ROOT)/C['hardware_source']).resolve()
    base=(QEP_ROOT/'.runtime/qep' if QEP_FEEDBACK else
          ROOT/('.runtime/experiment/final' if TIMING else '.runtime/experiment/ax04b'))
    if not source.is_relative_to(base) or source==XSA.parent:
        raise ValueError('The reused hardware must be in its original AX04B candidate')
    for dest in files:
        original=source/dest.name
        if not original.is_file():
            raise ValueError('Missing original PL artifact: '+str(original))
        if prepare and not dest.exists():
            dest.parent.mkdir(parents=True,exist_ok=True)
            with original.open('rb') as inp, dest.open('xb') as out:
                shutil.copyfileobj(inp,out)
        if dest.read_bytes()!=original.read_bytes():
            raise ValueError('Candidate PL artifact differs from its source: '+dest.name)
    return source


def ax04b_hardware_set(prepare=False):
    """Require one Vivado candidate and compare the actual embedded bit."""
    bit=XSA.with_suffix('.bit') if CANDIDATE else (ROOT/C['bitstream']).resolve()
    ltx=XSA.with_suffix('.ltx') if CANDIDATE else (ROOT/C['ltx']).resolve()
    stem=f'ax04b_{PROFILE.lower()}'
    bases=[CANDIDATE or ROOT/('.runtime/experiment' if ETHERNET else '.runtime/experiment/ax04b')]
    if PROFILE=='AN706' and not CANDIDATE:
        bases.append(ROOT/'.runtime/an706_control')
    if not any(XSA.is_relative_to(base.resolve()) for base in bases) or WS.parent!=XSA.parent.parent:
        raise ValueError('AX04B hardware and workspace must share one isolated candidate directory')
    if (XSA.name,bit.name,ltx.name)!=(stem+'.xsa',stem+'.bit',stem+'.ltx'):
        raise ValueError('Requested Vivado bundle does not match the chosen profile')
    if bit.parent!=XSA.parent or ltx.parent!=XSA.parent:
        raise ValueError('The XSA, bit and ltx must be from the same Vivado build')
    marker=XSA.parent/'ax04b_build_profile.txt'
    if AX05A_DQ:
        schema=XSA.parent/'ax05a_dq_schema.txt'
        files=(XSA,bit,ltx,marker,schema)
        if QEP_FEEDBACK:
            files+=(XSA.parent/'qep_debug_profile.txt',)
        source=ax04b_reused_hardware(files,prepare) if 'hardware_source' in C else XSA.parent
        if not all(p.is_file() for p in files):
            raise ValueError('Build the independent AX-05A PL bundle first')
        if schema.read_text().strip()!=AX05A_DQ:
            raise ValueError('Missing matching AX-05A PL observation schema')
    else:
        source=ax04b_reused_hardware((XSA,bit,ltx,marker),prepare)
    if marker.read_text().strip()!=PROFILE:
        raise ValueError('Vivado integrated another profile')
    qep_marker=source/'qep_debug_profile.txt'
    if qep_marker.exists()!=QEP_DEBUG or (QEP_DEBUG and qep_marker.read_text().strip()!='REAL_IO_QEP_DEBUG_R01'):
        raise ValueError('QEP debug marker differs from the requested candidate')
    debug=json.loads(ltx.read_text(encoding='utf-8'))['ltx_root']['ltx_data']
    ila={core['name'].rsplit('/',1)[-1]:core
         for probe_set in debug for core in probe_set['debug_cores'] if core['type']=='ILA_V3'}
    if set(ila)!={'realtime_ila'}:
        raise ValueError('Expected one combined realtime and PWM probe core')
    pins={pin['name']:pin for pin in ila['realtime_ila']['pins']}
    widths={'probe0':24 if QEP_DEBUG else 6,'probe1':32,'probe2':32,'probe3':128}
    if pins.keys()!=widths.keys():
        raise ValueError('Routed LTX probe set differs from the AX04B profile')
    for name,width in widths.items():
        pin=pins[name]
        if sorted((int(pin['leftIndex']),int(pin['rightIndex'])))!=[0,width-1]:
            raise ValueError('Routed LTX has an unexpected AX04B observation bus width: '+name)
    with zipfile.ZipFile(XSA) as archive:
        bits=[name for name in archive.namelist() if name.endswith('.bit')]
        if len(bits)!=1 or archive.read(bits[0])!=bit.read_bytes():
            raise ValueError('XSA embedded bit differs from the selected bitstream')
        sysdef=ElementTree.fromstring(archive.read('sysdef.xml'))
        if sysdef.find('SYSTEMINFO').get('PART')!='xczu5ev-sfvc784-2-i':
            raise ValueError('Unexpected FPGA part in XSA')
        hwh=ElementTree.fromstring(archive.read('design_1.hwh'))
        peripherals=hwh.findall(".//MODULE[@INSTANCE='ax04b_realtime_0']")
        if len(peripherals)!=1:
            raise ValueError('The XSA lacks the realtime AXI slave')
        irq=peripherals[0].find("./PORTS/PORT[@NAME='irq_o']")
        if irq is None or irq.get('SIGIS')!='INTERRUPT' or irq.get('SENSITIVITY')!='LEVEL_HIGH':
            raise ValueError('XSA realtime IRQ must be declared active-high level')
        modules={module.get('INSTANCE'):module for module in hwh.findall('.//MODULE')}
        test=str(int(PROFILE=='SELFTEST'))
        settings={'ax04b_realtime_0':{'SELFTEST':test},
                  'adc_observer_0':{'TEST_INPUT':test,'TEST_ABZ':test},
                  'realtime_ila':{'C_DATA_DEPTH':'8192','C_NUM_OF_PROBES':str(len(widths))}}
        if PROFILE=='AN706':
            settings['ax04b_realtime_0']['AN706_PROFILE']='1'
            settings['adc_observer_0']={'T11_PREVIEW':'1'} if T11 else {}
            if MBDL4:
                for instance in ('ax04b_realtime_0','adc_observer_0'):
                    settings[instance]['MBDL4']='1'
            if 'ax03c_an706_observer' not in modules['adc_observer_0'].get('VLNV',''):
                raise ValueError('XSA lacks the AN706 schema 2 observer')
        if QEP_DEBUG:
            settings['adc_observer_0']['ENCODER_FEEDBACK']='1'
            settings['realtime_ila']['C_EN_STRG_QUAL']='1'
            for name,width in widths.items():
                settings['realtime_ila']['C_'+name.upper()+'_WIDTH']=str(width)
            observer_clock=modules['adc_observer_0'].find("./PORTS/PORT[@NAME='s_axi_aclk']")
            ila_ports={port.get('NAME'):port.get('SIGNAME')
                       for port in modules['realtime_ila'].findall('./PORTS/PORT')}
            if not ila_ports['clk'] or ila_ports['clk']!=observer_clock.get('SIGNAME'):
                raise ValueError('QEP ILA is not on the encoder receiver clock')
            signals=('state','count','illegal','frame')
            for probe,signal in zip(widths,signals):
                expected='adc_observer_0_qep_debug_'+signal+'_o'
                if (ila_ports.get(probe)!=expected or
                    [net['name'] for net in pins[probe]['nets']]!=['design_1_i/'+expected]):
                    raise ValueError('QEP probe readback mismatch: '+probe)
        for instance,expected in settings.items():
            observed={param.get('NAME'):param.get('VALUE')
                      for param in modules[instance].findall('./PARAMETERS/PARAMETER')}
            if any(observed.get(name)!=value for name,value in expected.items()):
                raise ValueError('XSA parameters disagree with the chosen profile: '+instance)
    return bit,ltx,source


def ax04b_bsp():
    """Validate the BSP's address and the R5 domain's interrupt mapping."""
    platform=PLATFORM_WS/PLATFORM
    p=(platform/'export'/PLATFORM/'sw/r5_standalone/include/xparameters.h').read_text()

    def unique_macro(component,field):
        matches=re.findall(rf'^#define\s+(XPAR_{component}\w*_{field})\s+(0x[0-9a-fA-F]+)',p,re.M)
        values={int(value,16) for _,value in matches}
        if len(values)!=1:
            raise ValueError(f'Expected one actual BSP {component} {field} value')
        return values.pop(),matches[0][0]

    base,base_macro=unique_macro('AX04B_REALTIME','BASEADDR')
    diag_base,diag_macro=unique_macro('ADC_OBSERVER','BASEADDR')
    gic_base,_=unique_macro('XSCUGIC','BASEADDR')
    # Vitis emits only address macros for this generic RTL module. The R5
    # BSP's pruned device tree resolves the XSA fabric IRQ through its GIC.
    dts=platform/'psu_cortexr5_0/r5_standalone/bsp/hw_artifacts/psu_cortexr5_0_baremetal.dts'
    tree=dts.read_text(encoding='utf-8')

    nodes=dict(re.findall(r'(?m)^\s*([A-Za-z0-9_]+):[^\n{}]+\{([^{}]+)\};',tree))

    def named_node(name):
        key=f'xlnx,name = "{name}";'
        labels=[label for label,body in nodes.items() if key in body]
        if len(labels)!=1:
            raise ValueError('Missing unique R5 domain device tree node '+name)
        return labels[0]

    def cells(label,property_name):
        match=re.search(rf'^\s*{re.escape(property_name)}\s*=\s*<([^>]+)>;',nodes[label],re.M)
        if not match:
            raise ValueError(f'Missing R5 device tree property {label}/{property_name}')
        return match[1].split()

    peripheral=named_node('ax04b_realtime_0')
    kind,index,trigger=map(lambda item:int(item,0),cells(peripheral,'interrupts'))
    parent=cells(peripheral,'interrupt-parent')
    table=[int(item,0) for item in cells(peripheral,'reg')]
    test_source=[int(item,0) for item in cells(peripheral,'xlnx,selftest')]
    gic=named_node('psu_rcpu_gic')
    gic_table=[int(item,0) for item in cells(gic,'reg')]
    if len(parent)==1 and 'compatible = "interrupt-multiplex";' in nodes[parent[0].lstrip('&')]:
        parent=cells(parent[0].lstrip('&'),'interrupt-parent')
    if (kind,trigger)!=(0,4) or parent!=['&'+gic] or gic_table[1]!=gic_base:
        raise ValueError('AX04B IRQ is not an active-high SPI at the R5 GIC')
    if table!=[0,base,0,0x1000] or test_source!=[int(PROFILE=='SELFTEST')]:
        raise ValueError('R5 device tree address or test source differs from AX04B profile')
    # A GIC SPI device-tree index excludes the 32 SGI and PPI IDs.
    irq=index+32
    if base!=0x80002000 or diag_base!=0x80000000 or not 32<=irq<=1019:
        raise ValueError('BSP map disagrees with the AX04B register contract')
    if AX05A and unique_macro('PWM_CONFIG_BRIDGE','BASEADDR')[0]!=0x80001000:
        raise ValueError('BSP PWM diagnostics aperture disagrees with the AX05A contract')
    return dict(base=base,base_macro=base_macro,diag_base=diag_base,diag_macro=diag_macro,
                irq=irq,irq_sdt=(trigger<<12)|index,irq_source=dts.as_posix(),
                gic_base=gic_base,irq_trigger='high_level')


def ax04b_sources(e4_package=None):
    """Use the five actual compilation units from the selected model export."""
    model='AXU5EV_Motor_Control_System'
    names=[model+'.c',model+'_data.c','rtGetInf.c','rtGetNaN.c','rt_nonfinite.c']
    generated = GENERATED_R5
    if e4_package:
        from e4_params import ERT, configure
        configure(e4_package, verify=True)
        generated = ERT
    if not generated.is_relative_to(ROOT/'generated/experiment'):
        raise ValueError('Expected a versioned experiment model export')
    sources=[generated/name for name in names]
    sources+=sorted(generated.glob('*.h'))
    if e4_package:
        sources.append(e4_package / 'motor_params.h')
    elif MBDL4:
        from hashlib import sha256
        cfg=json.loads((ROOT/'scripts/motor_control_studio/motor.json').read_text(encoding='utf8'))
        files={'r5/'+p.name:sha256(p.read_bytes()).hexdigest()
               for p in sources if p.name!='motor_params.h'}
        digest=sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()
        if digest!=cfg['r5_sha256'] or cfg['fingerprint'] not in (GENERATED_R5/'motor_params.h').read_text():
            raise ValueError('Mismatch between ERT, motor_params.h and Studio')
    header=(generated/(model+'.h')).read_text(encoding='utf-8')
    version=re.search(r'^ \* Model version\s+: (\d+\.\d+)\s*$',header,re.M)
    expected_version = '1.175' if e4_package else MODEL_VERSION
    if (not version or version[1]!=expected_version or f"model '{model}'" not in header
            or 'ARM Compatible->ARM Cortex-R' not in header or 'ert.tlc' not in header):
        raise ValueError(f'Expected Cortex-R ERT export of {model} v{expected_version}')
    app_sources=ROOT/'firmware/r5/motor_control/ax04b'
    sources+=sorted(p for p in app_sources.glob('*') if p.suffix in ('.c','.h')
                    and (TIMING or p.stem!='ax04b_timing') and (e4_package or p.name!='e4_control.h'))
    if ETHERNET:
        ethernet=app_sources.parent/'ethernet'
        sources+=sorted(ethernet.glob('motor_control_*.[ch]'))
        transport=ROOT/'firmware/r5/ethernet'
        sources+=[transport/name for name in ('eth_platform.c','eth_service.c','eth_service.h','eth_protocol.h')]
        sources.append(ROOT/'integration/r5_ethernet/eth_model_if.h')
    if not all(s.is_file() for s in sources) or not any(s.parent==app_sources and s.suffix=='.c' for s in sources):
        raise ValueError('Missing AX04B model or R5 binding source')
    if len({s.name for s in sources})!=len(sources):
        raise ValueError('AX04B import contains duplicate source names')
    return sources


def ax04b_check_startup():
    bit,ltx,hardware_source=ax04b_hardware_set()
    r=passive_startup(WS,0,PLATFORM,APP,LAUNCH,platform_workspace=PLATFORM_WS)
    bsp=ax04b_bsp()
    elf=WS/APP/'build'/(APP+'.elf')
    mapping=elf.with_suffix('.map')
    platform=PLATFORM_WS/PLATFORM
    if 'export=SUCCESS' not in (platform/'export/.buildstatus').read_text():
        raise ValueError('Vitis platform export is incomplete')
    exported_xsa=platform/'export'/PLATFORM/'hw'/XSA.name
    if exported_xsa.read_bytes()!=XSA.read_bytes():
        raise ValueError('Vitis exported platform XSA differs from the selected Vivado build')
    for key,value in {'application_id':APP_ID,'mmio_base':bsp['base'],'diag_base':bsp['diag_base'],
                      'fabric_irq':bsp['irq'],'build_mode':RTL_MODE[PROFILE]}.items():
        if initialized_word(elf,'ax04b_'+key)!=value:
            raise ValueError('ELF identity/binding mismatch: '+key)
    linked=symbols(elf)
    if ('motor_control_qep_feedback_enable' in linked)!=(QEP_FEEDBACK or PROFILE=='AN706'):
        raise ValueError('ELF QEP feedback entry does not match the selected candidate')
    required={'PL_Frame_IRQ','Service_Request','AXU5EV_Motor_Control_System_initialize',
              'XScuGic_InterruptHandler','_irq_stack_end','__irq_stack'}
    if AX05A:
        # Functions used by the debugger/next transport are independently
        # visible even if the first console does not call every operation.
        required.update({'ax05a_submit','ax05a_read_sample','ax05a_read_diagnostics',
                         'ax05a_trace_start','ax05a_trace_poll','ax05a_trace_stop',
                         'ax05a_trace_info','ax05a_trace_read','ax05a_control_status'})
    if MBDL4:
        required.add('mbdl4_status')
    if ETHERNET:
        required.update({'MotorControlGemConnect','XEmacPs_IntrHandler','emac_bd_space',
                         'motor_control_net_poll','motor_control_reply','__wrap_outbyte'})
        removed={'motor_control_console_input','uart_send','uart_dump_next','uart_tx'}
        if removed.intersection(linked):
            raise ValueError('GEM3 ELF still contains a UART business console')
    if not required.issubset(linked):
        raise ValueError('ELF missing model, IRQ or IRQ stack symbols: '+str(sorted(required-linked.keys())))
    irq_stack=linked['__irq_stack']['address']-linked['_irq_stack_end']['address']
    if irq_stack!=IRQ_STACK_BYTES or not mapping.is_file():
        raise ValueError('Expected 16 KiB IRQ stack and a matching linker map')
    sources=ax04b_sources()
    loaded_objects=set(re.findall(r'^LOAD[^\n]*[\\/]([^\\/\s]+\.obj)\s*$',
                                  mapping.read_text(),re.M))
    baseline=os.environ.get('MOTOR_CONTROL_AN706_REVIEWED_BASELINE')
    for source in sources:
        imported=WS/APP/source.name
        expected=source.read_bytes()
        if PROFILE=='AN706' and not AN706_UNIFIED and baseline:
            # Compare frozen ELF inputs with their reviewed Git source revision.
            expected=subprocess.check_output(['git','show',baseline+':'+source.relative_to(ROOT).as_posix()],
                                             cwd=ROOT)
        if not imported.is_file() or imported.read_bytes()!=expected:
            raise ValueError('Vitis imported source differs from selected source: '+source.name)
        if source.suffix=='.c' and source.name+'.obj' not in loaded_objects:
            raise ValueError('Selected translation unit is absent from linker map: '+source.name)
    psu_init=platform/'hw/sdt/psu_init.tcl'
    psu=psu_init.read_text()
    for name in ('psu_ps_pl_isolation_removal','psu_ps_pl_reset_config'):
        if f'proc {name} {{}}' not in psu:
            raise ValueError('Missing matching PS initialization procedure: '+name)
    r.update(profile=PROFILE,application_id=f'0x{APP_ID:08x}',build_mode=RTL_MODE[PROFILE],
             model_version=MODEL_VERSION,generated_r5=GENERATED_R5.relative_to(ROOT).as_posix(),
             sources_match=True,linked_sources=[s.name for s in sources if s.suffix=='.c'],
             workspace=WS.as_posix(),elf=elf.as_posix(),map=mapping.as_posix(),
             bitstream=bit.as_posix(),ltx=ltx.as_posix(),xsa=XSA.as_posix(),
             hardware_source=hardware_source.as_posix(),matching_reused_hardware='hardware_source' in C,
             exported_xsa=exported_xsa.as_posix(),
             psu_init=psu_init.as_posix(),matching_embedded_bit=True,
             bsp=bsp,irq_stack_bytes=irq_stack,arm_execution='NOT_RUN',
             board_selftest='NOT_RUN',real_io='NOT_RUN',power_motion='NOT_RUN',
             irq_commit_latency_measurement='NOT_RUN')
    if AX05A:
        r.update(online_schema=1,dq_extension_id=AX05A_DQ)
    if ETHERNET:
        r.update(check_gem(platform, linked, bsp['irq']))
    if QEP_DEBUG:
        r['qep_debug']=QEP_CANDIDATE.name
        r['qep_feedback']=QEP_FEEDBACK
        if QEP_FEEDBACK:
            r['reused_platform']=(PLATFORM_WS/PLATFORM).as_posix()
    if TIMING:
        if not {'ax04b_timing_observe','__wrap_Xil_DCacheFlushRange',
                '__wrap_Xil_DCacheInvalidateRange'}.issubset(linked):
            raise ValueError('Timing recorder or GEM cache instrumentation is absent from the linked ELF')
        if (platform/'export'/PLATFORM/'sw/boot/fsbl.elf').read_bytes()!=timing_fsbl().read_bytes():
            raise ValueError('Timing candidate must use the accepted PR61 A53 FSBL')
        r.update(irq_timing=1, fsbl_source=timing_fsbl().as_posix())
    return r


def check_gem(platform, linked, frame_irq):
    include=platform/'export'/PLATFORM/'sw/r5_standalone/include'
    params=(include/'xparameters.h').read_text()
    options=(include/'lwipopts.h').read_text()
    timer=(include/'xtimer_config.h').read_text()
    number=lambda name: int(re.search(rf'^#define {name}\s+(0x[\da-fA-F]+)',params,re.M)[1],16)
    gem_base=number('XPAR_XEMACPS_0_BASEADDR')
    gem_sdt=number('XPAR_XEMACPS_0_INTERRUPTS')
    gem_irq=(gem_sdt & 0xfff)+32
    if (gem_base,gem_sdt,gem_irq,frame_irq)!=(0xff0e0000,0x403f,95,121):
        raise ValueError('Expected independent GEM3 and PL frame SPIs from the BSP')
    if ('#define SYS_LIGHTWEIGHT_PROT 0' not in options or
            re.search(r'^#define NO_SYS_NO_TIMERS\s+1',options,re.M) or
            '#define XTIMER_NO_TICK_TIMER' not in timer or 'XPAR_CPU_CORE_CLOCK_FREQ_HZ/64' not in timer):
        raise ValueError('Expected foreground-only lwIP and the ETH-02 PMU timebase')
    if '--wrap=outbyte' not in (WS/APP/'build/build.ninja').read_text():
        raise ValueError('Expected startup-only UART output in the link command')
    for name in ('emac_bd_space','_heap','_stack'):
        symbol=linked[name]
        if symbol['address']+symbol['bytes']>=0x10000000:
            raise ValueError('GEM DMA and app storage must be in low DDR')
    return dict(gem3_base=hex(gem_base),gem3_intid=gem_irq,gem3_trigger='high_level',
                gem3_priority='0xa0',frame_priority='0x90',tcp_port=5002,
                board_ethernet='NOT_RUN',network_irq_timing='NOT_RUN')


def ax04b_irq_stack():
    linker=WS/APP/'src/lscript.ld'
    text=linker.read_text()
    text,count=re.subn(r'^(_IRQ_STACK_SIZE\s*=\s*DEFINED\(_IRQ_STACK_SIZE\)\s*\?\s*_IRQ_STACK_SIZE\s*:\s*)\w+;',
                       rf'\g<1>0x{IRQ_STACK_BYTES:x};',text,flags=re.M)
    if count!=1:
        raise ValueError('Unexpected Vitis IRQ-stack linker symbol')
    linker.write_text(text,encoding='utf-8')

def bsp_address():
    p=(WS/PLATFORM/'export'/PLATFORM/'sw/r5_standalone/include/xparameters.h').read_text()
    matches=re.findall(r'^#define\s+(XPAR_\w*(?:ADC_OBSERVER|AX03B3)\w*_BASEADDR)\s+(0x[0-9a-fA-F]+)',p,re.M)
    values={int(v,16) for _,v in matches}
    if len(values)!=1:raise ValueError('Expected one actual BSP observer base')
    return values.pop(),matches[0][0]

def check_startup():
    if AX04B:
        return ax04b_check_startup()
    r=passive_startup(WS,0,PLATFORM,APP,LAUNCH)
    base,macro=bsp_address()
    elf=WS/APP/'build'/(APP+'.elf')
    if initialized_word(elf,'motor_control_application_id')!=0x4d435401:raise ValueError('Application ID')
    if initialized_word(elf,'motor_control_mmio_base')!=base:raise ValueError('BSP address mismatch')
    with zipfile.ZipFile(XSA) as z:
        if len([n for n in z.namelist() if n.endswith('.bit')])!=1:raise ValueError('Missing included bit')
    for key in ['bitstream','ltx']:
        if not (ROOT/C[key]).is_file():raise ValueError('Missing '+key)
    r.update(workspace=WS.as_posix(),xsa=XSA.as_posix(),elf=elf.as_posix(),
             observer_base=f'0x{base:08x}',observer_macro=macro,board='NOT_RUN',
             sample_service_timing='NOT_RUN',physical_link_verified=0)
    return r

def timing_fsbl():
    accepted=(ROOT/C['hardware_source']).resolve().parent/'vitis'/PLATFORM
    exported=accepted/'export'/PLATFORM
    if (exported/'hw'/XSA.name).read_bytes()!=XSA.read_bytes():
        raise ValueError('PR61 platform and timing XSA differ')
    return exported/'sw/boot/fsbl.elf'


def build(resume):
    if (WS/'startup_validation.json').exists():raise ValueError('Completed workspace preserved')
    if WS.exists() and not resume:raise ValueError('Use a new workspace; --resume only for this unfinished build')
    if AX04B:
        sources=ax04b_sources()
        ax04b_hardware_set(prepare=True)
    else:
        sources=[ROOT/'firmware/r5/motor_control/main.c']+[ROOT/'firmware/r5/encoder_feedback'/n for n in ('numeric_adapter.c','numeric_adapter.h')]
        sources.append(ROOT/'generated/encoder/encoder_test_scale.h')
        sources+=sorted(p for p in (ROOT/'generated/encoder/feedback_c').glob('*') if p.suffix in ('.h','.c'))
        if not any(p.name=='encoder_position_speed.c' for p in sources):raise ValueError('Generate the software numerical C first')
    import vitis
    client=vitis.create_client()
    try:
        client.set_workspace(str(WS))
        if REUSE_PLATFORM:
            export=PLATFORM_WS/PLATFORM/'export'
            if ('export=SUCCESS' not in (export/'.buildstatus').read_text() or
                (export/PLATFORM/'hw'/XSA.name).read_bytes()!=XSA.read_bytes()):
                raise ValueError('Firmware requires the accepted matching R01 platform')
            client.add_platform_repos(str(export))
        elif ETHERNET:
            from eth01_lwip_overlay import prepare
            client.add_embedded_sw_repo(level='LOCAL',path=str(prepare(ROOT,WS.parent,deferred_gem=True)))
        if not REUSE_PLATFORM:
            if resume:
                platform=client.get_component(name=PLATFORM)
            else:
                boot={'no_boot_bsp':False,'fsbl_target':'psu_cortexa53_0'}
                if TIMING:
                    fsbl=WS/'inputs/fsbl.elf'
                    fsbl.parent.mkdir(exist_ok=True)
                    shutil.copyfile(timing_fsbl(),fsbl)
                    boot={'no_boot_bsp':True,'fsbl_path':str(fsbl)}
                platform=client.create_platform_component(name=PLATFORM,hw_design=str(XSA),
                    cpu='psu_cortexr5_0',os='standalone',domain_name='r5_standalone',
                    generate_dtb=False,compiler='gcc',**boot)
            if ETHERNET:
                domain=platform.get_domain('r5_standalone')
                if not (WS/PLATFORM/'psu_cortexr5_0/r5_standalone/bsp/libsrc/lwip220').exists():
                    domain.set_lib('lwip220')
                for option,value in {'tcp_wnd':'8192','no_sys_no_timers':'false',
                                     'n_rx_descriptors':'16','n_tx_descriptors':'16'}.items():
                    domain.set_config(option='lib',param='lwip220_'+option,value=value,lib_name='lwip220')
            if platform.build()!=0:raise RuntimeError('Platform build failed')
        inputs=WS/'inputs';inputs.mkdir(exist_ok=True)
        if AX04B:
            bsp=ax04b_bsp()
            header=inputs/'ax04b_bsp.h'
            header.write_text('#pragma once\n#include "xparameters.h"\n'
                              f'#define AX04B_MMIO_BASE {bsp["base_macro"]}\n'
                              f'#define AX04B_DIAG_BASE {bsp["diag_macro"]}\n'
                              f'#define AX04B_FABRIC_IRQ_SDT 0x{bsp["irq_sdt"]:x}U\n'
                              f'#define AX04B_FABRIC_IRQ {bsp["irq"]}U\n'
                              f'#define AX04B_APPLICATION_ID 0x{APP_ID:08x}U\n'
                              f'#define AX04B_BUILD_MODE {RTL_MODE[PROFILE]}U\n',encoding='utf-8')
        else:
            _,macro=bsp_address()
            header=inputs/'encoder_feedback_hw.h'
            header.write_text('#include "xparameters.h"\n#define ENCODER_FEEDBACK_BASEADDR '+macro+'\n',encoding='utf-8')
        sources.append(header)
        if (WS/APP).exists():
            app=client.get_component(name=APP)
            for s in sources:shutil.copyfile(s,WS/APP/s.name)
        else:
            xpfm=PLATFORM_WS/PLATFORM/'export'/PLATFORM/(PLATFORM+'.xpfm')
            app=client.create_app_component(name=APP,platform=str(xpfm),domain='r5_standalone',template='empty_application')
            for s in sources:app.import_files(from_loc=str(s.parent),files=[s.name])
        app.set_app_config(key='USER_COMPILE_OPTIMIZATION_LEVEL',values='-O2')
        flags='-mcpu=cortex-r5 -mfpu=vfpv3-d16 -mfloat-abi=hard'
        if AX04B:
            flags+=' -fno-fast-math -ffp-contract=off -fstack-usage'
        if AX05A:
            flags+=' -DAX05A_ONLINE=1'
            app.set_app_config(key='USER_LINK_LIBRARIES',values=['m'])
        if ETHERNET:
            flags+=' -DMOTOR_CONTROL_ETHERNET=1'
        if TIMING:
            flags+=' -DAX04B_TIMING=1'
        if QEP_FEEDBACK:
            flags+=' -DAX04B_QEP_FEEDBACK=1'
        if PROFILE=='AN706':
            flags+=' -DMOTOR_CONTROL_AN706=1'
        if AN706_NOMINAL:
            flags+=' -DMOTOR_CONTROL_AN706_NOMINAL=1'
        if MBDL4:
            flags+=' -DMBDL4_CONTROL=1'
        if T11:
            flags+=' -DT11_PREVIEW=1'
        if AN706_UNIFIED:
            flags+=' -DMOTOR_CONTROL_AN706_UNIFIED=1'
        app.set_app_config(key='USER_COMPILE_OTHER_FLAGS',values=flags)
        link_flags=f'-Wl,-Map={APP}.map'
        if ETHERNET:
            link_flags+=' -Wl,--wrap=outbyte'
        if TIMING:
            link_flags+=' -Wl,--wrap=Xil_DCacheFlushRange -Wl,--wrap=Xil_DCacheInvalidateRange'
        app.set_app_config(key='USER_LINK_OTHER_FLAGS',values=link_flags)
        ld=app.get_ld_script();ld.set_stack_size('0x10000');ld.set_heap_size('0x40000' if ETHERNET else '0x4000')
        if AX04B:
            ax04b_irq_stack()
        if ETHERNET:
            script=WS/APP/'src/lscript.ld'
            text,count=re.subn(r'(psu_r5_ddr_0_memory_0[^\n]*LENGTH\s*=\s*)0x[0-9a-fA-F]+',
                              r'\g<1>0xFF00000',script.read_text())
            if count!=1:
                raise ValueError('Expected R5 DDR linker region for GEM')
            script.write_text(text,encoding='utf-8')
        if app.build()!=0:raise RuntimeError('Motor-control R5 build failed')
        (WS/APP/'build/.buildstatus').write_text('hw=SUCCESS\n',encoding='utf-8')
        launch_path=WS/APP/'_ide/launch.json'
        launch=json.loads(launch_path.read_text())
        p=json.loads((ROOT/'firmware/r5/ax02a/launch_first_wait.json').read_text())['configurations'][0]
        p['name']=LAUNCH
        fsbl_path=PLATFORM+'/export/'+PLATFORM+'/sw/boot/fsbl.elf'
        p['targetSetup']['zuInitialization']['usingFSBL']['fsblFile']=(
            (PLATFORM_WS/fsbl_path).as_posix() if REUSE_PLATFORM else '${workspaceFolder}/'+fsbl_path)
        p['targetSetup']['downloadElf'][0]['elfFile']='${workspaceFolder}/'+APP+'/build/'+APP+'.elf'
        launch['configurations']=[p]
        launch_path.write_text(json.dumps(launch,indent=2)+'\n',encoding='utf-8')
        (WS/'startup_validation.json').write_text(json.dumps(check_startup(),indent=2)+'\n',encoding='utf-8')
    finally:vitis.dispose()

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--resume',action='store_true')
    parser.add_argument('--check-startup',action='store_true')
    args=parser.parse_args()
    if args.check_startup:print(json.dumps(check_startup(),indent=2))
    else:build(args.resume);print('MOTOR_CONTROL_R5_BUILD_PASS')
