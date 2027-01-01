function [s,d,q] = microstep(s,n,x)
%#codegen
% Signed counts. s(1:5) responses, (6:10) P0 counts, (11:13) origin/min/max,
% (14:16) previous/50-tick/peak, (17) pre-window, (18) bias, (19) failure,
% (20) candidate at latch, (21) signed check, (22) latch count, (23) path.
% (24) first validation P0, (25) coast sum, (25:26) final quiet extrema.
d=0; q=0;
p=round(1000*x);
if n==0
    s(:)=0;
    s(11:15)=p;
end
if s(19)~=0
    return
end
s(12)=min(s(12),p);
s(13)=max(s(13),p);
s(23)=s(23)+abs(p-s(14));
if ~isfinite(x) || abs(p-s(14))>4
    s(19)=1;
elseif abs(p)>=110000 || abs(p-s(11))>3000 || (n<=30000 && s(13)-s(12)>2000)
    s(19)=2;
end
s(14)=p;
if rem(n,50)==0
    s(16)=max(s(16),abs(p-s(15)));
    s(15)=p;
    if s(16)>175
        s(19)=3;
    end
end
if s(19)~=0
    return
end
% One delayed reference. Observe from P0, not from the command tick.
if n<29000
    % Check pre-motion between adjacent orthogonal-pair pulses before
    % long free drift can consume the 2 mm identification span.
    k=max(1,min(4,2+floor((n-10000)/1200)));
    t=n-10500-1200*(k-2);
elseif n<39000
    k=5; t=n-30050;
else
    k=5; t=n-40050;
end
% Keep the two observations symmetric around P0, including free coast.
width=95; observe=205;
if k==5
    width=160; observe=210;
    % Measure one displacement per window. Average a symmetric 2 ms
    % segment of unpowered coast to suppress endpoint quantization.
    if t==1
        s(25)=0;
    elseif abs(t-1-observe)<=10
        s(25)=s(25)+p-s(10);
    end
end
if t==1-observe
    s(17)=p;
elseif t==1
    s(5+k)=p;
    if n==30051
        s(24)=p;
    end
    if abs(p-s(17))>2
        s(19)=4;
        return
    end
elseif k<5 && t==1+observe
    s(k)=p-2*s(5+k)+s(17);
elseif k==5 && t==11+observe
    s(5)=s(25)/21-(s(10)-s(17));
    if s(5)<40
        s(19)=7;
    elseif n<39000
        s(21)=s(5);
    else
        % Equal q, progressively more negative d. Compare the two
        % measured components to the independent four-pulse scale.
        % Penalize lost or excess forward response AND transverse
        % response with one squared residual (counts squared).
        transverse=4*(s(5)-s(21));
        amp=0.5*hypot(s(1)-s(2),s(3)-s(4));
        % Opposite probes cancel a shared translation in the fit.
        % Remove its measured mean from the forward validation too.
        common=(s(1)+s(2)+s(3)+s(4))*0.25;
        residual=s(21)-common-transverse-(4/3)*amp;
        if s(10)-s(24)<100 || 6*(residual*residual+transverse*transverse)>amp*amp
            s(19)=9;
        end
    end
end
if t>=0 && t<width
    a=0.025*min(20,min(t,width-t));
    axisD=[1 -1 0 0 -0.52-0.10*(n>=39000)];
    axisQ=[0 0 1 -1 0.76];
    d=axisD(k)*a;
    q=axisQ(k)*a;
end
if n==30000
    ra=(s(1)-s(2))*0.5;
    rb=(s(3)-s(4))*0.5;
    amp2=ra*ra+rb*rb;
    mismatch=max(abs(s(1)+s(2)),abs(s(3)+s(4)));
    if amp2<1600
        s(19)=5;
    elseif 4*mismatch*mismatch>amp2
        s(19)=6;
    else
        scale=2*pi/30000;
        middle=(s(12)+s(13))*0.5;
        s(22)=p;
        s(20)=mod(atan2(-ra,rb)+(p-middle)*scale,2*pi);
        s(18)=mod(s(20)-p*scale,2*pi);
    end
elseif n==41879
    s(25:26)=p;
elseif n>41879
    s(25)=min(s(25),p);
    s(26)=max(s(26),p);
    if n==41999 && (s(21)<40 || s(26)-s(25)>2)
        s(19)=8;
    end
end
end
