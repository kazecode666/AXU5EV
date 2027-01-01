function count=ax04_probe_counts(t)
% Counter-only contract, using R5 gap100 response words. No dynamics.
% The ramp is an integer sequence, not a predicted motor displacement.
n=(0:t.done+9)';
p=zeros(size(n));
steps=[0 0 -92 92 100 100];
for k=1:6
    start=t.p0+(k-1)*t.period;
    p=p+sign(steps(k))*min(abs(steps(k)),max(0,n-start));
end
count=uint32(mod(p,2^32));
end
