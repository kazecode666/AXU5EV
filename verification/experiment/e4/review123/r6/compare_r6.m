function compare_r6(work)
% Check counter contract vectors in the model and standalone ERT MEX.
mdl='AXU5EV_Motor_Control_System';
assert(strcmp(get_param(mdl,'Dirty'),'off'))
ports=find_system(mdl,'SearchDepth',1,'BlockType','Inport');
outputs=find_system(mdl,'SearchDepth',1,'BlockType','Outport');
idx=find(strcmp(get_param(outputs,'Name'),'reference_commit'),1);
addpath(fullfile(work,'ert_work'),'-begin');
assert(strcmpi(which('ax04_control_mex'),fullfile(work,'ert_work',['ax04_control_mex.' mexext])))
timing=axu5ev_probe_timing(); raw=[zeros(timing.done+10,1),double(ax04_probe_counts(timing))];
for locked=[false,true]
    n=(timing.done+1010); k=(0:n-1)'; t=k*.0001;
    cmd=zeros(n,20);cmd(:,[8 16])=1;cmd(1001,17)=1;
    count=uint32([repmat(raw(1,2),1000,1);raw(1:n-1000,2)]);
    if locked,count(:)=count(1);end
    yes=true(n,1);no=~yes;cfg=[.03 .10 .40 0 0 5];
    inputs={cmd,count,uint32(k*500),uint64(k*5000),yes,uint32(0*k),yes,yes,yes,no,...
            yes,yes,no,no,zeros(n,5),repmat(cfg,n,1)};
    ds=Simulink.SimulationData.Dataset;
    ds=ds.addElement(t,'PL_Frame_IRQ');ds=ds.addElement(t(end),'Service_Request');
    for j=1:numel(inputs)
        ds=ds.addElement(setinterpmethod(timeseries(inputs{j},t),'zoh'),get_param(ports{j+2},'Name'));
    end
    in=Simulink.SimulationInput(mdl);in=in.setExternalInput(ds);
    in=in.setModelParameter('SaveOutput','on','OutputSaveName','yout','SaveFormat','Dataset',...
        'StopTime',num2str(t(end),17),'SolverType','Fixed-step','Solver','FixedStepDiscrete',...
        'FixedStep','0.0001','Decimation','1');
    out=sim(in);
    z=squeeze(double(out.yout{idx}.Values.Data));
    if size(z,2)==n,z=z';end
    ax04_control_mex('initialize');actual=zeros(n,8);
    for i=1:n
        ax04_control_mex('tune',cfg');
        y=ax04_control_mex('irq',cmd(i,:)',count(i),uint32(500*k(i)),uint64(5000*k(i)),...
            true,uint32(0),true,true,true,false,true,true,false,false);
        actual(i,:)=y.reference_commit(:)';
        assert(y.runtime_frame(4)==(~locked && i>=timing.done+1001))
    end
    err=max(abs(z-actual),[],'all');
    fprintf('locked %d frames %d references 8 max_abs %.16g done %d\n',locked,n,err,y.runtime_frame(4))
    assert(err<1e-10 && all(isfinite(actual),'all'))
end
end
