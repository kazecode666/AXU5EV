function [model,dut,cleanup,source_dut]=axu5ev_experiment_pl_boundary(boundary)
% Materialize one PL boundary using the I/O and configuration in the PL model.
root=fileparts(fileparts(fileparts(fileparts(mfilename('fullpath')))));
source='AXU5EV_Experiment_PL_HDL';
file=fullfile(root,'simulation','experiment','pl',[source '.slx']);
if ~bdIsLoaded(source),load_system(file);end
actual=System.IO.Path.GetFullPath(get_param(source,'FileName'));
assert(strcmpi(char(actual),char(System.IO.Path.GetFullPath(file))), ...
    'The open PL model resolves to a different source.');
assert(strcmp(get_param(source,'SimulationStatus'),'stopped') && ...
    strcmp(get_param(source,'Dirty'),'off'),'Stop and save the PL model before extracting a boundary.');

names={'Current_Preprocess','Encoder_Angle','Control_Angle','FOC_DUT','Duty_To_Compare','AN706_Preprocess'};
groups={'Current_Sampling','Encoder','Angle_Selection','FOC','Duty_Compare','AN706_Sampling'};
boundary=validatestring(boundary,names);
group=groups{strcmp(names,boundary)};
stage=[source '/' group];
source_dut=[stage '/' boundary];
assert(getSimulinkBlockHandle(source_dut)>0,'Missing PL boundary %s.',boundary);

% A distinct in-memory model keeps the other rates out of the HDL compile.
base=['AXU5EV_PL_Build_' group];
model=base;
suffix=0;
while bdIsLoaded(model)
    suffix=suffix+1;
    model=sprintf('%s_%d',base,suffix);
end
new_system(model);
cleanup=onCleanup(@()close_system(model,0));
Simulink.SubSystem.copyContentsToBlockDiagram(stage,model);
config=copy(getConfigSet(source,['HDL_' group]));
config.Name='PL_Boundary';
attachConfigSet(model,config);
setActiveConfigSet(model,config.Name);
if strcmp(boundary,'FOC_DUT')
    old=get_param(source,'ModelWorkspace');
    workspace=get_param(model,'ModelWorkspace');
    variables=whos(old);
    for k=1:numel(variables)
        name=variables(k).name;
        assignin(workspace,name,getVariable(old,name));
    end
end
dut=[model '/' boundary];
set_param(model,'Dirty','off');
end
