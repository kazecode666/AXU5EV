function c = init_params()
% AQM30-B2 并联 · MBDL4，离线修改后重新生成。电流 Apeak，位置 mm，时间 s。
%% 系统与 PWM
c.pwm_hz = 10000;
c.dead_us = 1;
c.ts_acr = 1/c.pwm_hz;
c.ts_asr = 1e-3;
c.ts_pos = 1e-2;

%% 电机
c.rs = 1.45;
c.ld = 0.0118;
c.lq = c.ld;
c.tau = 30;
c.kf = 30.4/sqrt(2);
c.udc = 48;             % 名义值，不代替 CH5

%% ADC 与 QEP
c.nm_count = 1000;
c.delay_n = 50;
c.zero_n = 1024;
c.i_gain = 0.00346790660511364;
c.dc_gain = c.i_gain;
c.u_gain = 0.0030517578125;
c.phase_sign = [1 1 1]; % Ia Ib Ic，现场确认
c.qep_sign = 1;

%% 电流环
c.id_limit = 0.50;
c.iq_limit = 1.20;      % 原 F28335 AQM 的给定上限，不是硬件过流阈值
c.xi = 1/sqrt(2);
c.kp_acr = c.lq/(4*c.xi^2*c.ts_acr);
c.ki_acr = c.kp_acr*c.rs/c.lq;
c.kaw_acr = min(0.2,c.ts_acr*c.rs/c.lq);
c.mod_max = 0.9;

%% 速度环
c.kp_asr = 0.03;
c.ki_asr = 0.05;
c.kaw_asr = 0.4;
c.iq_int_limit = 0.20;
c.v_limit = 20;
c.acc_up = 100;
c.acc_dn = 100;
c.v_ff_eps = 0.5;
c.v_over_eps = 3;
c.v_zero = 0;
%% 位置环与轨迹
c.kp_pos = 5;
c.x_dead = 0.02;
c.v_pos = c.v_limit;
c.v_traj = c.v_pos;
c.a_traj = 200;
c.j_traj = 1000;
c.ready_n = 5;
c.ramp_s = 0.2;

%% 初始对齐
c.id_align = 0.5;
c.rise_n = 10000;
c.hold_n = 30000;
c.fall_n = 2000;
c.theta_align = 0;
c.trim = 0;

%% 驱动与保护
c.x_soft = 110;
c.x_hard = 120;
c.udc_min = 12;
c.udc_max = 60;
c.host_ms = 2500;
% 三项全零表示现场依据尚未确认，禁止准备功率输出。
c.i_trip = 0;       % 三相任一相实测绝对值，Apeak
c.v_trip = 0;       % 编码器实测速率绝对值，mm/s
c.v_margin = 0;     % 给定至跳闸的最小速度余量，mm/s

%% 旧工作区兼容 · 不参与运行
c.v_meas_zero = 0.5;   % 旧模型保留，未进入现役运算
c.v_meas_max = 500;    % 旧参数，不是已实现的超速跳闸
c.iq_start = 0.40;     % 当前模型没有摩擦补偿注入
c.iq_run = 0.05;
end
