function axu5ev_experiment_initialize_model(model,parameters)
% Assign an explicit parameter snapshot to one independent experiment model.
% The caller chooses when its reviewed source model is saved.
assert(bdIsLoaded(model),'Open the experiment source model first.');
assert(startsWith(model,'AXU5EV_Experiment_') || ...
    strcmp(model,'AXU5EV_Motor_Control_System'),'Expected an experiment source model.');
assert(strcmp(get_param(model,'SimulationStatus'),'stopped'));
workspace=get_param(model,'ModelWorkspace');
workspace.DataSource='Model File';
names=fieldnames(parameters);
for index=1:numel(names)
    name=names{index};
    assignin(workspace,name,parameters.(name));
end
if strcmp(model,'AXU5EV_Motor_Control_System')
    % Independent E4 ceiling. Legacy commands still use v_ref_max/V_pos_max_mmps.
    source=fileparts(fileparts(fileparts(mfilename('fullpath'))));
    e4=jsondecode(fileread(fullfile(source,'MotorControl','e4.json')));
    assignin(workspace,'E4_Speed_Max_mmps',e4.v_max);
    signals={'Init_Done','Init_State_Num','id_init_ref','Angle_Init_EN', ...
        'Theta_Offset_auto','x_align_mm_latch','iq_init_ref'};
    for index=1:numel(signals)
        signal=Simulink.Signal;
        signal.DataType='double';
        signal.InitialValue='0';
        assignin(workspace,signals{index},signal);
    end
end
end
