function cfg = motor_config(folder,c,protectionFile)
% 从唯一参数入口产生本轮模型快照、PL 标识和离线清单。
if nargin<2, c=init_params(); end
assert(~isfile(fullfile(folder,'params.json')),'Use a fresh parameter directory');
% 调参入口只提供给定上限。保留旧构建格式，避免把缺失保护当成允许启动。
guard = {'i_trip','v_trip','v_margin'};
present = isfield(c,guard);
assert(~any(present) || all(present));
unified=nargin==3 && strcmp(protectionFile,'e4');
if unified
    assert(~any(present) && isequaln(c,init_params()),'E4 requires current daily parameters');
    spec=jsondecode(fileread(fullfile(fileparts(mfilename('fullpath')),'e4.json')));
    c.u_gain=spec.u_gain;
    c.v_max=spec.v_max;
    c.u_test_limit=spec.u_test_limit;
    c.u_test_q24=round(c.u_test_limit*2^24);
    for name=guard
        c.(name{1})=spec.(name{1});
    end
    present(:)=true;
elseif nargin==3
    assert(~any(present) && isequaln(c,init_params()),'Protection requires the current daily parameters');
    [c,record]=read_motor_protection(protectionFile,c);
    present(:)=true;
end
if ~any(present)
    c.i_trip=0;
    c.v_trip=0;
    c.v_margin=0;
end
sim=fileparts(fileparts(mfilename('fullpath')));
addpath(fullfile(sim,'experiment','parameters'),fullfile(sim,'experiment','pl'),fullfile(sim,'experiment','scripts'));
for name=fieldnames(c)'
    value=c.(name{1});
    assert(isreal(value) && all(isfinite(value)) && (isscalar(value) || strcmp(name{1},'phase_sign')),name{1});
end
assert(c.rs>0 && c.ld>0 && c.lq>0 && c.kf>0 && c.xi>0);
assert(c.kp_acr>0 && c.ki_acr>0 && c.kaw_acr>0 && c.kaw_acr<=1);
assert(c.iq_limit>0 && c.iq_limit<=1.2 && c.id_limit>0 && c.id_limit<=0.5);
assert(c.id_align>0 && c.id_align<=c.id_limit && c.iq_int_limit>0 && c.iq_int_limit<=min(c.iq_limit,0.2));
if unified
    assert(1<=c.v_traj && c.v_traj<=c.v_pos && c.v_pos<=c.v_limit && c.v_limit<=c.v_max && c.v_max<=30);
    assert(c.a_traj>=1 && c.j_traj>=1);
    % Only a reference-ramp budget. Real stopping distance requires measurement.
    assert(c.v_max^2/(2*c.acc_dn)<(c.x_hard-c.x_soft)/2);
    assert(c.v_trip==100 && c.v_margin>=10 && c.v_max+c.v_margin<=c.v_trip);
else
    assert(c.v_limit>0 && c.v_limit<=20 && c.v_pos>0 && c.v_pos<=c.v_limit && c.v_traj>0 && c.v_traj<=c.v_pos);
end
assert(c.acc_up>0 && c.acc_up<=100 && c.acc_dn>0 && c.acc_dn<=100);
assert(c.a_traj>0 && c.a_traj<=200 && c.j_traj>0 && c.j_traj<=1000);
assert(c.x_soft>=0.001 && c.x_soft>c.x_dead && c.x_dead>=0 && c.x_soft<=110 && c.x_hard>c.x_soft && c.x_hard<=120);
assert(c.kp_pos>0 && c.kp_asr>0 && c.ki_asr>0 && c.kaw_asr>0 && c.kaw_asr<=1);
assert(c.ramp_s>0 && c.v_ff_eps>=0 && c.v_over_eps>=0 && c.v_zero>=0);
ticks=[c.rise_n c.hold_n c.fall_n c.ready_n c.delay_n];
assert(all(ticks==fix(ticks) & ticks>=1 & ticks<=65535) && c.delay_n<255);
assert(c.pwm_hz==10000 && c.dead_us==1 && c.ts_acr==1e-4 && c.ts_asr==1e-3 && c.ts_pos==1e-2);
assert(c.nm_count==1000 && c.tau==30 && c.qep_sign==1 && c.zero_n==1024 && c.host_ms==2500);
assert(c.udc_min==12 && c.udc_max==60 && c.mod_max==0.9 && c.udc==48 && c.trim==0 && c.theta_align==0);
assert(isequal(size(c.phase_sign),[1 3]) && all(abs(c.phase_sign)==1));
gains=round([c.i_gain c.dc_gain c.u_gain]*2^24);
if unified
    % Match the Studio fit and the offline generator at exact half codes.
    scaled=c.u_gain*2^24;
    base=floor(scaled);
    gains(3)=base+(scaled-base>0.5 || (scaled-base==0.5 && mod(base,2)==1));
end
assert(all(gains>0 & gains<=intmax('int32')));
assert(round(c.x_soft*1000)==c.x_soft*1000);
cfg=axu5ev_experiment_parameters(c);
c.trip_ready=any([c.i_trip c.v_trip c.v_margin]~=0);
c.trip_q24=floor(c.i_trip*2^24);
if c.trip_ready
    % 2 A 是定点模型输入包络，不能用作设备额定值。
    assert(c.i_trip>0 && c.i_trip<=cfg.FOC_Fixed_Config.Ranges.phase_current_A, ...
        'Motor:Range','i_trip outside phase-current envelope');
    assert(c.trip_q24>round(hypot(c.iq_limit,c.id_limit)*2^24), ...
        'Motor:Range','i_trip must exceed the reference vector after quantization');
    assert(c.v_margin>0 && c.v_trip>c.v_limit && c.v_trip>=c.v_limit+c.v_margin, ...
        'Motor:Range','Insufficient speed margin');
    assert(c.v_trip<=cfg.FOC_Fixed_Config.Ranges.omega_abs_radps*c.tau/(2*pi), ...
        'Motor:Range','v_trip outside electrical speed envelope');
end
% Metadata is fingerprinted but never assigned to either model.
if unified
    assert(c.trip_ready,'E4 requires explicit protection');
    c.protection_source='e4-design-v1';
elseif nargin==3
    assert(c.trip_ready,'Explicit protection cannot be disabled');
    if startsWith(record,'offline:')
        c.protection_source='offline-only';
    else
        c.protection_source='bench-v1';
    end
    c.protection_record=record;
elseif any(present)
    c.protection_source='offline-only';
end
c.psi=cfg.PMLSM_psi_f_Wb;
c.ki_ts_acr=c.ki_acr*c.ts_acr;
c.ki_ts_asr=c.ki_asr*c.ts_asr;
c.align_n=sum(ticks(1:3));
c.x_count=round(c.x_soft*1e6/c.nm_count);
c.iq_q24=round(c.iq_limit*2^24);
c.id_q24=round(c.id_limit*2^24);
assert(c.iq_q24>0 && c.id_q24>0 && c.id_align/c.rise_n*2^24>=1);
c.i_q24=gains(1); c.dc_q24=gains(2); c.u_q24=gains(3);
q=cfg.FOC_Fixed_Config.Coefficients;
c.kp_q40=q.Kp.quantized*2^40;
c.ki_ts_q40=q.KiTs.quantized*2^40;
c.kaw_q40=q.Kaw_d.quantized*2^40;
assert(all([c.kp_q40 c.ki_ts_q40 c.kaw_q40]>0));
if ~isfolder(folder),mkdir(folder);end
f=fopen(fullfile(folder,'params.json'),'w','n','UTF-8');assert(f>=0);
clean=onCleanup(@()fclose(f));
fprintf(f,'%s\n',jsonencode(c,PrettyPrint=true));
end
