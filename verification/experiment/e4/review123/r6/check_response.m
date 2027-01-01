function check_response()
% Direct arithmetic on archived words. No timing substitution or motor model.
[t,ticks]=axu5ev_probe_timing();
fprintf('separation %.9f -> %.9f deg\n',atand(.62/.76)-atand(.52/.76),2*atand(.52/.76));
fprintf('old/new q A*tick %.3f %.3f, peaks %.9f %.9f -> %.9f\n',...
    .38*140,.38*(t.width-t.ramp),hypot(.26,.38),hypot(.31,.38),hypot(.26,.38));
fprintf('old and new measurements are NOT interchangeable\n')
for id=[96001 96002 2045]
    r=[0 0 -59 59]; v=[95.7143 94.2381]; gap=152;
    if id==2045
        r=[87 -99 0 0]; v=[131.0952381 125.047619]; gap=237;
    end
    a=hypot(r(1)-r(2),r(3)-r(4))/2;
    b=mean(r);
    for k=0:3*(id==2045)
        % Add a single count in before, at P0, or at the end of check 1.
        old=[0 1 -2 1/21]; fresh=[0 1 -2 1]/(2*t.half+1);
        u=v(1)+old(k+1); w=v(1)+fresh(k+1);
        side=4*(v(2)-u); err=u-b-side-4*a/3;
        oldScore=6*(side^2+err^2)/a^2;
        f=(w+v(2)-2*b)/(2*.76); h=(w-v(2))/(2*.52);
        newScore=4*((f-a)^2+h^2)/a^2;
        if k==0 || id==2045
            fprintf('%d word %d R1 %.9f %.9f normalized scores %.9f %.9f pass %d %d\n',...
                id,k,u,w,oldScore,newScore,oldScore<=1,newScore<=1)
        end
        assert((oldScore<=1)==(id~=2045 || k==2))
        assert(newScore>1)
        % Feed only the last arithmetic branch of the exact chart source.
        s=zeros(1,26);s(1:4)=r;s(10)=gap-(k==2);s(21)=w;s(25)=v(2)*(2*t.half+1);
        y=microstep(s,5*t.period+t.finish,0,ticks);
        assert(y(19)==9)
    end
end
% Unit impulse coefficient on the counter contract, not a noise scan.
count=double(ax04_probe_counts(t));
count(count>=2^31)=count(count>=2^31)-2^32;
where=[-Inf -t.observe-2*t.half 0 t.observe];
for k=1:4
    s=zeros(1,26);
    for n=0:t.done-1
        extra=n==t.latch+t.p0+where(k);
        s=microstep(s,n,(count(n+1)+extra)/1000,ticks);
    end
    delta=s(21)-100;
    fprintf('contract word %d delta %.12f rawP0 %.0f gap %.0f verdict %.0f\n',...
        k-1,delta,s(24),s(10)-s(24),s(19))
    assert(abs(delta-fresh(k))<1e-10)
    % The independent raw 100-count separation gate is still exact.
    assert(s(19)==9*(k==3))
end
fprintf('PASS formula, coefficients, raw boundary and decision checks\n')
end
