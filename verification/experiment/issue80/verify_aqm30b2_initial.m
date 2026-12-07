function out = verify_aqm30b2_initial(scene, outputDir, modelDir)
% Run one Issue #80 case in the saved pure-simulation models.
% A session with these models already loaded is protected from this run.
arguments
    scene (1,:) char {mustBeMember(scene,{'current','speed','position','speed_limit','float','aum3'})}
    outputDir (1,:) char
    modelDir (1,:) char = fullfile(fileparts(fileparts(fileparts(fileparts(mfilename('fullpath'))))), 'simulation','closed_loop')
end
if ~isfolder(outputDir), mkdir(outputDir); end
root = modelDir;
oldPath = path;
cleanupPath = onCleanup(@() path(oldPath));
addpath(root,fullfile(root,'parameters'),fullfile(root,'components'));
model = 'AXU5EV_Hybrid_ClosedLoop';
models = ["AXU5EV_Hybrid_ClosedLoop","AXU5EV_R5_Runtime","PMLSM_FOC_FixedPoint", ...
    "AXU5EV_PL_Algorithm_Library","PMLSM_PI_FOC_Float_Baseline"];
assert(~any(arrayfun(@bdIsLoaded,models)), 'AXU5EV:ModelsLoaded', ...
    'Use a MATLAB session where the pure-simulation models are not loaded.');
alignmentNames = {'Init_Done','Init_State_Num','id_init_ref','Angle_Init_EN', ...
    'Theta_Offset_auto','x_align_mm_latch'};
priorAlignment = captureBase(alignmentNames);
cleanupAlignment = onCleanup(@() restoreBase(alignmentNames,priorAlignment));
cfg = Simulink.fileGenControl('getConfig');
cleanupCfg = onCleanup(@() Simulink.fileGenControl('setConfig','config',cfg));
Simulink.fileGenControl('set','CacheFolder',fullfile(outputDir,'cache'),'CodeGenFolder',fullfile(outputDir,'codegen'),'createDir',true);
params = probeParameters('AQM30-B2');
switch scene
    case 'current'
        params.Host_Position_Loop_EN=0; params.Host_Close_Loop_EN=0;
        params.Host_Iq_Test_Mode=1; params.Host_Id_A=.1; params.Host_Iq_A=.15;
        stopTime=.38; reversal=.17;
    case 'speed'
        params.Host_Position_Loop_EN=0; params.Host_Speed_mmps=5;
        stopTime=1.4; reversal=.65;
    case 'speed_limit'
        params.Host_Position_Loop_EN=0; params.Host_Speed_mmps=5;
        params.M1A_Load_ts=setinterpmethod(timeseries([0;7;0;0],[0;.25;.27;.75]),'zoh');
        stopTime=.75; reversal=NaN;
    case 'position'
        stopTime=3; reversal=1.27;
    case 'float'
        model='PMLSM_PI_FOC_Float_Baseline';
        params.Host_Position_Loop_EN=0; params.Host_Close_Loop_EN=0;
        params.Host_Iq_Test_Mode=1; params.Host_Id_A=.1; params.Host_Iq_A=.15;
        stopTime=.38; reversal=.17;
    case 'aum3'
        params=probeParameters('AUM3'); stopTime=.15; reversal=NaN;
end
in = Simulink.SimulationInput(model);
names = fieldnames(params);
prior = captureBase(names);
cleanupBase = onCleanup(@() restoreBase(names,prior));
cleanupModels = onCleanup(@() closeProbeModels(root,models));
for k = 1:numel(names)
    assignin('base',names{k},params.(names{k}));
end
in = in.setModelParameter('StopTime',num2str(stopTime));
if isnan(reversal)
    out=sim(in);
else
    s=simulation(in);
    initialize(s);
    cleanupRun=onCleanup(@() stopProbe(s));
    step(s,PauseTime=reversal);
    switch scene
        case {'current','float'}
            setBlockParameter(s,block(model,1985),'Value','-0.15');
        case 'speed'
            setBlockParameter(s,block(model,1982),'Value','-5');
        case 'position'
            setBlockParameter(s,block(model,1981),'Value','-1');
    end
    setBlockParameter(s,block(model,2063),'Value','1');
    if ismember(scene,{'current','float'})
        step(s,PauseTime=.31);
        setBlockParameter(s,block(model,1989),'Value','1');
        step(s,PauseTime=.312);
        setBlockParameter(s,block(model,1989),'Value','0');
    end
    step(s,PauseTime=stopTime);
    stopProbe(s);
    out=s.SimulationOutput;
end
report(out,scene,outputDir);
end

function params = probeParameters(profile)
AXU5EV_Simulation_Motor=profile;
init_AXU5EV;
AX01B_Use_C=0; AX01B_Use_RTL=0;
Host_Target_mm=1;
params=struct;
names=who;
names=setdiff(names,{'profile','params','Alignment_Index','Alignment_Signal','Alignment_Signal_Names'});
for k=1:numel(names)
    params.(names{k})=eval(names{k});
end
end

function prior = captureBase(names)
prior = struct;
for k=1:numel(names)
    name=names{k};
    if evalin('base',sprintf('exist(''%s'',''var'')',name))
        prior.(name)=evalin('base',name);
    end
end
end

function restoreBase(names,prior)
for k=1:numel(names)
    name=names{k};
    if isfield(prior,name)
        assignin('base',name,prior.(name));
    else
        evalin('base',['clear ' name]);
    end
end
end
function closeProbeModels(root,models)
for model = models
    if bdIsLoaded(model) && startsWith(get_param(model,'FileName'),root,IgnoreCase=true)
        close_system(model,0);
    end
end
end

function p=block(model,sid)
p=Simulink.ID.getFullName([model ':' num2str(sid)]);
end
function stopProbe(s)
if ~strcmp(s.Status,'inactive'), terminate(s); end
end
function report(out,scene,root)
names=["id_ref_A","id","iq_ref_A","iq","v_ref_mmps","v_mmps","accepted_target_mm","x_mm", ...
    "vd_cmd","vq_cmd","vd_applied","vq_applied","duty_u_applied","duty_v_applied","duty_w_applied","x_d","x_q","du_d_z","du_q_z","x_speed","speed_memory","Ready","effective_reset"];
endTime=out.logsout.get('x_mm').Values.Time(end);
dt=.001;
if ismember(scene,{'current','float'}),dt=.0002;end
if strcmp(scene,'float')
    names=["id","iq","vd_applied","vq_applied","duty_u_applied","duty_v_applied","duty_w_applied","effective_reset"];
end
t=(0:dt:endTime)';
data=table(t);
for n=names
    sig=out.logsout.get(n).Values;
    [tt,index]=unique(sig.Time,'last');
    d=reshape(double(sig.Data),numel(sig.Time),[]);
    if isscalar(tt)
        data.(n)=repmat(d(index,1),size(t));
    else
        data.(n)=interp1(tt,d(index,1),t,'previous','extrap');
    end
    fprintf('%s min %.8g max %.8g end %.8g\n',n,min(d,[],'all'),max(d,[],'all'),d(end,1));
end
writetable(data,fullfile(root,[scene '.csv']));
end
