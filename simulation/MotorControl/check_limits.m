function check_limits(folder)
% 临时降低给定范围，只对干净的工作区做一次 ERT 导出，不保存模型。
assert(~isfolder(folder));
c=init_params();
for bad=[0 -1 1.21 Inf NaN]
    trial=c; trial.iq_limit=bad;
    try
        motor_config(folder,trial);
    catch err
        assert(strcmp(err.identifier,'MATLAB:assertion:failed') || strcmp(err.message,'iq_limit'));
        continue
    end
    error('Invalid Iq was accepted');
end
c.iq_limit=0.25; c.v_limit=10; c.v_pos=10; c.v_traj=10;
c.hold_n=29990; c.x_soft=100;
cfg=motor_config(folder,c);
model='AXU5EV_Motor_Control_System';
assert(strcmp(get_param(model,'Dirty'),'off') && strcmp(get_param(model,'SimulationStatus'),'stopped'));
ws=get_param(model,'ModelWorkspace');
for name=fieldnames(cfg)'
    old.(name{1})=getVariable(ws,name{1});
end
restore=onCleanup(@()reset_model(model,old)); %#ok<NASGU>
reset_model(model,cfg);
axu5ev_experiment_generate_control(fullfile(folder,'ert_work'),fullfile(folder,'r5'),struct('run_validation',false));
end

function reset_model(model,cfg)
axu5ev_experiment_initialize_model(model,cfg);
set_param(model,'Dirty','off');
end
