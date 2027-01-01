function result=ax04_validate_micro_motion(output_dir)
% Counter contract only. Independently calculate the expected waveform.
t=axu5ev_probe_timing();
count=ax04_probe_counts(t);
axis=[.5 0;-.5 0;0 .5;0 -.5;.26 .38;-.26 .38];
bias=mod(pi+46*(2*pi/30000),2*pi);
tests=["normal","locked","last_reset","last_invalid","last_duplicate"];
calls=0;
for test=tests
    ax04_control_mex('initialize');
    cmd=zeros(20,1);cmd([8 16])=1;
    for n=-1000:t.done+5
        index=max(1,n+1);
        raw=count(index);
        if test=="locked",raw=count(1);end
        cmd(17)=n==0;
        cmd(18)=test=="last_reset" && n>=t.done;
        valid=~(test=="last_invalid" && n==t.done);
        k=1000+n-(test=="last_duplicate" && n==t.done);
        y=ax04_control_mex('irq',cmd,raw,uint32(500*k),uint64(5000*k),valid,uint32(0), ...
            true,true,true,false,true,true,false,false);
        calls=calls+1;
        a=y.reference_commit;
        assert(all(isfinite(a)) && norm(a(1:2))<=.5+1e-12)
        if n<0
            assert(~y.runtime_frame(4) && ~y.runtime_frame(5))
        elseif test=="locked"
            assert(~y.runtime_frame(4))
            if n>t.latch,assert(~any(a(1:2)) && ~y.runtime_frame(5));end
        elseif n<t.done || test=="normal"
            state=1+(n>=t.period)+(n>=t.latch)+(n>=t.done);
            assert(y.runtime_frame(5)==state && y.runtime_frame(4)==(state==4))
            u=mod(n,t.period)-t.p0+1;
            envelope=max(0,min([u,t.width-u,t.ramp]))/t.ramp;
            ref=axis(min(6,floor(n/t.period)+1),:)'*envelope;
            assert(a(5)==(n<t.latch) && max(abs(a(1:2)-ref))<1e-10)
            assert(abs(a(4)-bias*(n>=t.latch))<1e-10)
        else
            assert(~y.runtime_frame(4) && ~any(a(1:2)))
            if test=="last_duplicate",break;end % Rejection must hold state on the duplicate.
        end
    end
end
result=struct('status','PASS','cases',tests,'irq_calls',calls, ...
    'safety',struct('checks',calls),'source','R6 counter-only IRQ, held QEP and terminal interruptions');
f=fopen(fullfile(output_dir,'alignment_control_result.json'),'w');
assert(f>=0)
cleanup=onCleanup(@()fclose(f)); %#ok<NASGU>
fprintf(f,'%s\n',jsonencode(result,PrettyPrint=true));
end
