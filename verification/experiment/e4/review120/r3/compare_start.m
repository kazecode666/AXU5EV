function compare_start(work)
% Replay the first 2000 IRQs of the early-block and reversal cases from soft_limit.py.
mdl='AXU5EV_Motor_Control_System';
ports=find_system(mdl,'SearchDepth',1,'BlockType','Inport');
outputs=find_system(mdl,'SearchDepth',1,'BlockType','Outport');
idx=find(strcmp(get_param(outputs,'Name'),'loop_observation'),1);
assert(strcmpi(which('ax04_control_mex'),fullfile(work,'ert_work',['ax04_control_mex.' mexext])));
n=2000; k=(0:n-1)'; j=k-999; t=k*0.0001;  % Use the solver's exact grid for the last IRQ as well.
yes=true(n,1); no=~yes;
cfg=[.03 .15 .6 1 .1 5];
for d=[1 -1]
    count=uint32(mod(d*(109999+(j>=2 & j<=6)),2^32));
    for reverse=[false true]
        cmd=zeros(n,20); cmd(:,7:8)=1;
        cmd(j>0 & j<1000,2)=5*d;
        if reverse, cmd(j>=10,2)=-5*d; end
        inputs={cmd,count,uint32(k*500),uint64(k*5000),yes,uint32(0*k),yes,yes,yes,no,...
            yes,yes,no,no,zeros(n,5),repmat(cfg,n,1)};
        ds=Simulink.SimulationData.Dataset;
        ds=ds.addElement(t,'PL_Frame_IRQ');
        ds=ds.addElement(t(end),'Service_Request');
        for p=1:numel(inputs)
            ts=timeseries(inputs{p},t);
            ds=ds.addElement(setinterpmethod(ts,'zoh'),get_param(ports{p+2},'Name'));
        end
        in=Simulink.SimulationInput(mdl);
        in=in.setExternalInput(ds);
        in=in.setModelParameter('SaveOutput','on','OutputSaveName','yout','SaveFormat','Dataset',...
            'StopTime',num2str(t(end),17),'SolverType','Fixed-step','Solver','FixedStepDiscrete',...
            'FixedStep','0.0001','Decimation','1');
        out=sim(in);
        z=squeeze(double(out.yout{idx}.Values.Data));
        if size(z,2)==n, z=z'; end
        ax04_control_mex('initialize');
        actual=zeros(n,14);
        for i=1:n
            ax04_control_mex('tune',cfg');
            y=ax04_control_mex('irq',cmd(i,:)',count(i),uint32(500*k(i)),uint64(5000*k(i)),...
                true,uint32(0),true,true,true,false,true,true,false,false);
            actual(i,:)=y.loop_observation(:)';
        end
        err=max(abs(z-actual),[],'all');
        f=z(j>=0,11);
        starts=nnz(diff([false; f~=0])==1);
        assert(err<1e-11 && isequal(isnan(z),isnan(actual)));
        assert(starts==reverse && f(end)==-d*0.1*reverse && z(j==990,6)==cmd(j==990,2));
        fprintf('direction %+d reverse %d frames %d max abs %.17g r990 %.2f F %.2f starts %d\n',...
            d,reverse,n,err,z(j==990,6),f(end),starts);
    end
end
end
