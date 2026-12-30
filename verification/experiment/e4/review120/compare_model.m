function compare_model(work)
% Same root events and feedback for the SLX, Cortex-R MEX and frozen C replay.
model='AXU5EV_Motor_Control_System';
addpath(fullfile(work,'ert_work'));
ports=find_system(model,'SearchDepth',1,'BlockType','Inport');
outputs=find_system(model,'SearchDepth',1,'BlockType','Outport');
N=14500; k=(0:N-1)'; t=k/10000;
cmd=zeros(N,20); cmd(:,7:8)=1;
cmd(k>=1000 & k<3300,2)=10;
cmd(k>=4600 & k<6300,2)=-5;
cmd(k>=6500 & k<8200,2)=5;
cmd(k>=8200 & k<8220,7:8)=0;
cmd(k>=8200 & k<8220,9)=1;
cmd(k>=8500,6)=1;
% A short opposite 40 mm/s encoder ramp forces saturation at the default gains,
% then 40 mm/s along the command exercises the overshoot reset.
pulse=4*(min(100,max(0,k-2100))-min(100,max(0,k-1850)));
count=uint32(10000+pulse+round(min(200,max(0,k-2600))*1.8)-120*(k>=9000));
yes=true(N,1); no=~yes;
cfg=repmat([.03 .05 .2 0 0 5],N,1);
cfg(k>=10000,6)=4;
cfg(k>=11500,1:3)=repmat([.041910 3.775682 .4],sum(k>=11500),1);
inputs={cmd,count,uint32(k*500),uint64(k*5000),yes,uint32(0*k),yes,yes,yes,no,yes,yes,no,no,zeros(N,5),cfg};
ds=Simulink.SimulationData.Dataset;
ds=ds.addElement(t,'PL_Frame_IRQ');
ds=ds.addElement(t(end),'Service_Request');
for j=1:numel(inputs)
    ts=timeseries(inputs{j},t);
    ds=ds.addElement(setinterpmethod(ts,'zoh'),get_param(ports{j+2},'Name'));
end
in=Simulink.SimulationInput(model);
in=in.setExternalInput(ds);
in=in.setModelParameter('SaveOutput','on','OutputSaveName','yout','SaveFormat','Dataset',...
    'StopTime',num2str(t(end),17),'SolverType','Fixed-step','Solver','FixedStepDiscrete',...
    'FixedStep','0.0001','Decimation','1');
out=sim(in);
names=get_param(outputs,'Name');
ax04_control_mex('initialize');
actual=zeros(N,14+41+8);
for j=1:N
    ax04_control_mex('tune',cfg(j,:)');
    y=ax04_control_mex('irq',cmd(j,:)',count(j),uint32(500*(j-1)),uint64(5000*(j-1)),...
        true,uint32(0),true,true,true,false,true,true,false,false);
    actual(j,:)=[y.loop_observation(:);y.runtime_frame(:);y.reference_commit(:)]';
end
offset=0;
for key={'loop_observation','runtime_frame','reference_commit'}
    sig=out.yout{find(strcmp(names,key{1}),1)}.Values;
    z=squeeze(double(sig.Data));
    if size(z,2)==N, z=z'; end
    assert(size(z,1)==N);
    cols=offset+(1:size(z,2));
    err=max(abs(z-actual(:,cols)),[],'all');
    fprintf('%s %d frames, max abs %.17g\n',key{1},N,err);
    assert(err<1e-11 && isequal(isnan(z),isnan(actual(:,cols))));
    offset=cols(end);
end
writematrix([double(count),cmd,cfg,actual(:,1:14)],fullfile(work,'replay.csv'));
disp('SOURCE_MEX_PASS')
end
