function [p,provenance]=axu5ev_experiment_parameters(c)
% AX-04 experiment parameters, loaded into experiment model workspaces only.
% The AQM30-B2 Parallel R/L, encoder and 48V definitions come from Issue42.
% Current PI uses the existing xi method. Outer-loop gains retain the AQM
% backup candidate because total moving mass has not been measured.
if nargin==0
    saved=path; reset_path=onCleanup(@()path(saved));
    addpath(fullfile(fileparts(fileparts(fileparts(mfilename('fullpath')))),'MotorControl'));
    c=init_params();
end
p=struct;
p.Experiment_Parameter_Version=uint32(20261117);
p.Hardware_Binding_Complete=false;
p.Physical_Calibration_Valid=false;
p.Total_Moving_Mass_Known=false;
p.Total_Moving_Mass_kg=NaN;

% Apeak and millimetre conventions follow the copied Runtime and FOC.
p.PMLSM_Rs_ohm=c.rs;
p.PMLSM_Ld_H=c.ld;
p.PMLSM_Lq_H=c.lq;
p.PMLSM_tau_NN_m=c.tau/1000;
p.Tau_e_mm=c.tau;
p.Grating_Resolution_mm_per_count=c.nm_count/1e6;
p.Encoder_Nanometres_Per_Count=uint32(c.nm_count);
p.Encoder_Counts_Per_Electrical_Period=uint32(c.tau*1e6/c.nm_count);
p.PMLSM_Kf_peak_N_per_Apeak=c.kf;
p.PMLSM_psi_f_Wb=p.PMLSM_Kf_peak_N_per_Apeak/(1.5*2*pi/p.PMLSM_tau_NN_m);
p.Udc=c.udc;

% The active R5 model uses these periods for its feedback window and divider
% thresholds. A new hardware period also requires a matching PL candidate.
p.Ts_ACR=c.ts_acr;
p.Ts=p.Ts_ACR;
p.Ts_ASR=c.ts_asr;
p.Ts_POS=c.ts_pos;
assert(positive_integer_ratio(p.Ts_ASR/p.Ts_ACR) && ...
    positive_integer_ratio(p.Ts_POS/p.Ts_ASR), ...
    'AX04:LoopPeriods','Outer-loop periods must be whole multiples of their input period.');
% Accepted positions are separated by delay_N current-control intervals.
p.delay_N=c.delay_n;
assert(positive_integer_ratio(p.delay_N) && p.delay_N<255, ...
    'AX04:FeedbackWindow','The delay must contain 1 to 254 feedback intervals.');
p.Feedback_Tick_Hz=uint32(50000000);
p.Feedback_Id_Step=uint32(500);
ticks_per_frame=double(p.Feedback_Tick_Hz)*p.Ts_ACR;
assert(positive_integer_ratio(ticks_per_frame) && ...
    mod(round(ticks_per_frame),double(p.Feedback_Id_Step))==0, ...
    'AX04:FeedbackClock','The frame must contain a whole number of ticks per feedback ID.');
p.Feedback_Tick_Step=uint64(round(ticks_per_frame));

% Continuous Ki and per-sample Ki*Ts are distinct quantities.
p.Tuning_Current_Xi=c.xi;
p.Kp_ACR=c.kp_acr;
p.Ki_ACR=c.ki_acr;
p.Kaw_d=c.kaw_acr;
p.Kaw_q=p.Kaw_d;
% Preserve the source debug limits, including its 0.5 A alignment target.
p.Experiment_Id_Limit_A=c.id_limit;
p.Experiment_Iq_Limit_A=c.iq_limit;

% Preserved AQM-backup outer-loop candidates. These require later tuning.
p.Kp_ASR=c.kp_asr;
p.Ki_ASR=c.ki_asr;
p.Kaw_s=c.kaw_asr;
p.Kp_pos=c.kp_pos;
p.Iq_int_limit=c.iq_int_limit;
p.Speed_loop_Iq_Limit=p.Experiment_Iq_Limit_A;
p.Pos_deadband=c.x_dead;
p.V_pos_max_mmps=c.v_pos;
p.Iq_fric_start=c.iq_start;
p.Iq_fric_run=c.iq_run;
p.v_ff_eps=c.v_ff_eps;
p.v_over_eps=c.v_over_eps;
p.v_ref_max=c.v_limit;
p.v_ref_set_rate_up=c.acc_up;
p.v_ref_set_rate_dn=c.acc_dn;
p.v_ref_set_step_up=p.v_ref_set_rate_up*p.Ts_ACR;
p.v_ref_set_step_dn=p.v_ref_set_rate_dn*p.Ts_ACR;
p.v_ref_zero_eps=c.v_zero;
p.v_meas_zero_eps=c.v_meas_zero;
p.V_meas_max=c.v_meas_max;

% Preserve the Runtime five-state alignment and explicit manual start.
p.theta_align_const=c.theta_align;
p.Theta_Offset_Fine=c.trim;
[timing,p.ProbeTicks]=axu5ev_probe_timing();
p.Ramp_Ticks=timing.period;
p.Hold_Ticks=timing.latch-timing.period;
p.Id_Release_Ramp_Ticks=timing.done-timing.latch;
p.Id_Init_Target=c.id_align;
p.Id_Init_Step=p.Id_Init_Target/timing.ramp;

p.Host_Start_s=0.05;
p.Host_Load_N=0;
p.Host_Traj_Vmax=c.v_traj;
p.Host_Traj_Amax=c.a_traj;
p.Host_Traj_Jmax=c.j_traj;
p.Host_Speed_Ramp_s=c.ramp_s;
p.Host_Ready_Ticks=c.ready_n;
p.Host_AutoStart_EN=0;

p.X_min_soft=-c.x_soft;
p.X_max_soft=c.x_soft;
p.X_min_hard=-c.x_hard;
p.X_max_hard=c.x_hard;

% AN9238 calibration is supplied by explicit frame/configuration ports.
p.ADC_Manual_Offset_Valid_A=false;
p.ADC_Manual_Offset_Valid_B=false;
p.ADC_Calibration_Log2_N=uint8(log2(c.zero_n));

foc=struct('Rs',p.PMLSM_Rs_ohm,'Ld',p.PMLSM_Ld_H, ...
    'Lq',p.PMLSM_Lq_H,'psi',p.PMLSM_psi_f_Wb, ...
    'Kp_ACR',p.Kp_ACR,'Ki_ACR',p.Ki_ACR, ...
    'Kaw_d',p.Kaw_d,'Kaw_q',p.Kaw_q,'Ts_ACR',p.Ts_ACR,'Udc',p.Udc);
p.FOC_Fixed_Parameters=foc;
p.FOC_Fixed_Config=axu5ev_experiment_foc_fixed_config(foc);

provenance=struct( ...
    'motor','AQM30-B2 Parallel; Issue42', ...
    'phase_rl','R_LL/2 and L_LL/2; Ld=Lq model assumption', ...
    'flux','DERIVED from Kf_peak and F=1.5*(2*pi/tau)*psi*iq', ...
    'bus','CH5 measured, nominal Udc for model only', ...
    'current_limits','MotorControl/init_params.m, Apeak', ...
    'outer_loops','AQM F28335 backup candidate; mass-dependent retuning pending', ...
    'moving_mass','UNKNOWN; coil mass is not used as total moving mass', ...
    'calibration','PHYSICAL_CALIBRATION_PENDING', ...
    'hardware','HW_BINDING_PENDING; BOARD_NOT_RUN');
end

function is_integer=positive_integer_ratio(value)
is_integer=isfinite(value) && value>=1 && abs(value-round(value))<=eps(value);
end
