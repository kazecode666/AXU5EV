function result=axu5ev_experiment_generate_control_angle(work_dir)
% Generate just the AX04B angle/omega boundary from the unified PL source.
report=axu5ev_experiment_generate_pl(fullfile(work_dir,'build'),work_dir,'control_angle');
boundary=report.models{1};
file=fullfile(boundary.generated_directory,'AX04B_Angle_Control_Angle.sv');
assert(isfile(file),'Generated angle selector is missing.');
result=struct('status','PASS','model',boundary.source,'dut',boundary.dut, ...
    'sv',file,'checkhdl',boundary.checkhdl);
if nargout==0,disp(result);end
end
