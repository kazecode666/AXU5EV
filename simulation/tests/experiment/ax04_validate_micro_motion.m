function result=ax04_validate_micro_motion(output_dir)
% Replay the R5 common-offset regression seed without injection. Only raw QEP enters the DUT.
root=fileparts(fileparts(fileparts(fileparts(mfilename('fullpath')))));
file=fullfile(root,'verification','experiment','e4','review123','r5','angle34.csv');
r=readmatrix(file,'NumHeaderLines',1);
assert(r(1,1)==0 && all(r(2:end,1)==r(1:end-1,2)+1) && r(end,2)==42005)
slots=repelem(r(:,[3 6 7 8]),r(:,2)-r(:,1)+1,1);
count=uint32(slots(:,1));
tests=["normal","locked","last_reset","last_invalid","last_duplicate"];
calls=0;
for test=tests
    ax04_control_mex('initialize');
    cmd=zeros(20,1);cmd([8 16])=1;
    for n=-1000:42005
        index=max(1,n+1);
        raw=count(index);
        if test=="locked",raw=count(1);end
        cmd(17)=n==0;
        cmd(18)=test=="last_reset" && n>=42000;
        valid=~(test=="last_invalid" && n==42000);
        k=1000+n-(test=="last_duplicate" && n==42000);
        y=ax04_control_mex('irq',cmd,raw,uint32(500*k),uint64(5000*k),valid,uint32(0), ...
            true,true,true,false,true,true,false,false);
        calls=calls+1;
        a=y.reference_commit;
        assert(all(isfinite(a)) && norm(a(1:2))<=.5+1e-12)
        if n<0
            assert(~y.runtime_frame(4) && ~y.runtime_frame(5))
        elseif test=="locked"
            assert(~y.runtime_frame(4))
            if n>30000,assert(~any(a(1:2)) && ~y.runtime_frame(5));end
        elseif n<42000 || test=="normal"
            state=1+(n>=10000)+(n>=30000)+(n>=42000);
            assert(y.runtime_frame(5)==state && y.runtime_frame(4)==(state==4))
            assert(a(5)==(n<30000) && max(abs(a([1 2 4])-slots(index,2:4)'))<1e-10)
        else
            assert(~y.runtime_frame(4) && ~any(a(1:2)))
            if test=="last_duplicate",break;end % Rejection must hold state on the duplicate.
        end
    end
end
result=struct('status','PASS','cases',tests,'irq_calls',calls, ...
    'safety',struct('checks',calls),'source','R5 external IRQ, held QEP and terminal interruptions');
f=fopen(fullfile(output_dir,'alignment_control_result.json'),'w');
assert(f>=0)
cleanup=onCleanup(@()fclose(f)); %#ok<NASGU>
fprintf(f,'%s\n',jsonencode(result,PrettyPrint=true));
end
