function [model,dut,cleanup,source_dut,file]=axu5ev_experiment_pl_boundary(boundary,file)
% Materialize one PL boundary using the I/O and configuration in the PL model.
names={'Current_Preprocess','Encoder_Angle','Control_Angle','FOC_DUT','Duty_To_Compare','AN706_Preprocess'};
groups={'Current_Sampling','Encoder','Angle_Selection','FOC','Duty_Compare','AN706_Sampling'};
boundary=validatestring(boundary,names);
group=groups{strcmp(names,boundary)};
if nargin < 2 || isempty(file)
    root=fileparts(fileparts(fileparts(fileparts(mfilename('fullpath')))));
    pl=fullfile(root,'simulation','experiment','pl');
    if strcmp(boundary,'Current_Preprocess')
        file=fullfile(pl,'legacy','AXU5EV_Experiment_PL_HDL_AN9238.slx');
    else
        file=fullfile(pl,'AXU5EV_Experiment_PL_HDL.slx');
    end
end
[~,source]=fileparts(file);
source_dut=[source '/' group '/' boundary];
source_file=file;
if bdIsLoaded(source)
    % A saved snapshot also avoids a stale same-name model after a Git checkout.
    source_file=[tempname '.slx'];
    [ok,message]=copyfile(file,source_file);
    assert(ok,'%s',message);
    [~,source]=fileparts(source_file);
end
load_system(source_file);
source_cleanup=onCleanup(@()close_source(source,source_file,file)); %#ok<NASGU>
stage=[source '/' group];
assert(getSimulinkBlockHandle([stage '/' boundary])>0,'Missing PL boundary %s.',boundary);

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

function close_source(model,loaded_file,original_file)
close_system(model,0);
if ~strcmp(loaded_file,original_file)
    delete(loaded_file);
end
end
