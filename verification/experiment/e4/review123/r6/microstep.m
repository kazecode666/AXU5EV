function [s,d,q] = microstep(s,n,x,clock)
%#codegen
% Signed counts. s(1:5) responses, (6:10) P0 counts, (11:13) origin/min/max,
% (14:16) previous/50-tick/peak, (17) pre-window, (18) bias, (19) failure,
% (20) candidate at latch, (21) signed check, (22) latch count, (23) path.
% (24) first validation P0, (25:26) sums reused for quiet extrema.
period=clock(1); p0=clock(2); ramp=clock(3); width=clock(4);
observe=clock(5); h=clock(6); quiet=clock(7); latch=clock(8); done=clock(9);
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
elseif abs(p)>=110000 || abs(p-s(11))>3000 || (n<=latch && s(13)-s(12)>2000)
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
% Same envelope and same displacement measurement in all six slots.
slot=floor(n/period);
t=n-period*slot-p0;
k=min(slot+1,5);
samples=2*h+1;
if t==-observe-3*h
    s(25:26)=0;
end
% Means centred at -observe-2*h, -h and +observe relative to P0.
% The first nonzero request is at P0, applied one tick later.
if abs(t+observe+2*h)<=h
    s(25)=s(25)+p;
elseif abs(t+h)<=h
    s(26)=s(26)+p;
elseif abs(t-observe)<=h
    s(25)=s(25)+p;
end
if t==-observe
    s(17)=p;
elseif t==0
    s(5+k)=p;
    if slot==4
        s(24)=p;
    end
    if abs(p-s(17))>2
        s(19)=4;
        return
    end
end
% Opposite d components measure the sine term directly. Equal q
% measures the forward projection independently of the four-pulse fit.
dc=0.52; qc=0.76;
if t==observe+h
    s(k)=(s(25)-2*s(26))/samples;
    if slot>=4
        if s(5)<40
            s(19)=7;
        elseif slot==4
            s(21)=s(5);
        else
            amp=0.5*hypot(s(1)-s(2),s(3)-s(4));
            common=(s(1)+s(2)+s(3)+s(4))*0.25;
            forward=(s(21)+s(5)-2*common)/(2*qc);
            side=(s(21)-s(5))/(2*dc);
            % Disk about the independent positive-q response. The
            % limiting rays are tangent at +/-30 degrees (sin 30 = 1/2).
            if s(10)-s(24)<100 || 4*((forward-amp)^2+side^2)>amp^2
                s(19)=9;
            end
        end
    end
end
u=t+1;
if u>=0 && u<width
    a=(0.5/ramp)*min(ramp,min(u,width-u));
    axisD=[1 -1 0 0 dc -dc];
    axisQ=[0 0 1 -1 qc qc];
    d=axisD(slot+1)*a;
    q=axisQ(slot+1)*a;
end
if n==latch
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
elseif n==done-quiet-1
    s(25:26)=p;
elseif n>done-quiet-1
    s(25)=min(s(25),p);
    s(26)=max(s(26),p);
    if n==done-1 && (s(21)<40 || s(26)-s(25)>2)
        s(19)=8;
    end
end
end
