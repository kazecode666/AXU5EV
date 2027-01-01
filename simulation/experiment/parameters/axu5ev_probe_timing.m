function [t,ticks]=axu5ev_probe_timing()
% E4 only. All offsets are zero based at the 10 kHz controller rate.
t.period=1200;       % existing spacing of the four stator pulses
t.ramp=20;
t.width=95;          % identical current envelope for fit and verification
t.observe=205;       % centre of unpowered observation relative to P0
t.half=10;           % three equal 21-sample means
t.quiet=120;
% The centre of the baseline at P0 is -half. Mirror the end about it.
t.p0=1+t.observe+3*t.half;
t.finish=t.p0+t.observe+t.half;
t.latch=4*t.period;
t.done=6*t.period;
assert(2*t.ramp<t.width && t.width<t.observe-t.half)
assert(t.finish<t.period-t.quiet && t.done<65536)
ticks=[t.period t.p0 t.ramp t.width t.observe t.half t.quiet t.latch t.done];
end
