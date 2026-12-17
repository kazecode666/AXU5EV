function generate_motor(folder,protectionFile)
% 离线生成正式控制程序。使用新的本地输出目录。
base=fileparts(mfilename('fullpath'));
r5='AXU5EV_Motor_Control_System';
pl='Motor_PL';
assert(startsWith(strrep(char(folder),char(92),'/'),'D:/Project/AXU5EV/.runtime/','IgnoreCase',true));
assert(~isfolder(folder),'Use a new output directory.');
assert(~bdIsLoaded(pl),'Close the saved Motor_PL before HDL generation.');
if nargin==1
    cfg=motor_config(folder);
else
    cfg=motor_config(folder,init_params(),protectionFile);
    profile=jsondecode(fileread(fullfile(folder,'params.json')));
    assert(strcmp(profile.protection_source,'bench-v1'),'Offline profile cannot generate a release');
end
folders=Simulink.fileGenControl('getConfig');
cleanup=onCleanup(@()Simulink.fileGenControl('setConfig','config',folders));
Simulink.fileGenControl('set','CacheFolder',fullfile(folder,'cache'), ...
    'CodeGenFolder',fullfile(folder,'code'),'createDir',true);
file=fullfile(fileparts(base),'experiment',[r5 '.slx']);
load_system(file);
assert(strcmpi(get_param(r5,'FileName'),file) && strcmp(get_param(r5,'Dirty'),'off'));
axu5ev_experiment_initialize_model(r5,cfg);
save_system(r5);
plFile=fullfile(base,[pl '.slx']);
load_system(plFile);
ws=get_param(pl,'ModelWorkspace');
for key=fieldnames(cfg)'
    assignin(ws,key{1},cfg.(key{1}));
end
save_system(pl);
close_system(pl,0);
axu5ev_experiment_generate_control(fullfile(folder,'ert_work'),fullfile(folder,'r5'),struct('run_validation',false));
axu5ev_experiment_generate_pl(fullfile(folder,'hdl_work'),fullfile(folder,'hdl'),'foc',plFile);
assert(system(sprintf('python "%s" "%s" --seal',fullfile(base,'params.py'),folder))==0);
end
