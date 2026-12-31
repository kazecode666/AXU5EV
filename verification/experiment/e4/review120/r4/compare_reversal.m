function compare_reversal(work)
% Section 11.1. Compare both sides and all three hit timings with the real model.
mdl='AXU5EV_Motor_Control_System';
ports=find_system(mdl,'SearchDepth',1,'BlockType','Inport');
outputs=find_system(mdl,'SearchDepth',1,'BlockType','Outport');
idx=find(strcmp(get_param(outputs,'Name'),'loop_observation'),1);
assert(strcmpi(which('ax04_control_mex'),fullfile(work,'ert_work',['ax04_control_mex.' mexext])));
n=3000; k=(0:n-1)'; j=k-999; t=k*0.0001;  % Use the solver's exact grid for the last IRQ as well.
yes=true(n,1); no=~yes;
cfg=[.03 .15 .6 1 .1 5];
for d=[1 -1]
    for hit=[999 1000 1001]
        count=uint32(mod(d*(109999+(j>=hit)),2^32));
        cmd=zeros(n,20); cmd(:,7:8)=1;
        cmd(j>0 & j<1000,2)=5*d;
        cmd(j>=1000,2)=-5*d;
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
        assert(err<1e-11 && isequal(isnan(z),isnan(actual)));
        f=-d*z(:,11); r=-d*z(:,6);
        starts=nnz(diff([false; f>0])==1);
        assert(starts==1 && max(f)==0.1 && all(r(f>0)>0.5));
        assert(z(j==990,11)==d*0.1 && z(j==1000,11)==0);
        assert(j(find(f>0,1))==j(find(j>=1000 & r>0.5,1)));
        fprintf('side %+d hit %d frames %d max abs %.17g first %d peak %+.2f starts %d\n',...
            d,hit,n,err,j(find(f>0,1)),-d*max(f),starts);
    end
end
end
