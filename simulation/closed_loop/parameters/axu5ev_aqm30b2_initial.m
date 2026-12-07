function [motor, gains] = axu5ev_aqm30b2_initial(Ts_i, Ts_v)
%AQM30-B2 Parallel starting point for Issue #80, in Apeak and mm/s.
motor = struct('Rs',1.45,'Ld',0.0118,'Lq',0.0118,'mass',1.9, ...
    'period_m',0.03,'Kf',30.4/sqrt(2),'Udc',48);
motor.psi = motor.Kf/(1.5*2*pi/motor.period_m);

gains.xi = 1;
gains.h = 10;
gains.Tc = Ts_i/2 + Ts_i/2 + 15e-6; % PWM application, ZOH, typical AD7606 analog delay.
gains.Kp_ACR = motor.Ld/(4*gains.xi^2*gains.Tc);
gains.Ki_ACR = gains.Kp_ACR*motor.Rs/motor.Ld;
gains.KiTs_ACR = gains.Ki_ACR*Ts_i;
gains.Kaw_d = Ts_i*motor.Rs/motor.Ld;
gains.Kaw_q = gains.Kaw_d;

gains.feedback_intervals = 50;
gains.omega_i = gains.Kp_ACR/motor.Ld;
gains.Tsum_v = 1/gains.omega_i + Ts_v + gains.feedback_intervals*Ts_i/2;
gains.Ti_v = gains.h*gains.Tsum_v;
gains.Kv = 1000*motor.Kf/motor.mass;
gains.Kp_ASR = (gains.h+1)/(2*gains.h*gains.Tsum_v*gains.Kv);
gains.Ki_ASR = gains.Kp_ASR/gains.Ti_v;
gains.KiTs_ASR = gains.Ki_ASR*Ts_v;
gains.Kaw_s = Ts_v/gains.Ti_v;
gains.Kp_pos = 5;
end
