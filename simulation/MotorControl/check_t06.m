function check_t06(root,frozen)
% Reuse checked ERT/HDL inputs in a new offline directory. No model load.
saved=path;
restore=onCleanup(@()path(saved));
assert(~isfolder(root));
script=fullfile(fileparts(mfilename('fullpath')),'params.py');
for name=["formal","reduced"]
    src=fullfile(frozen,name);
    assert(system(sprintf('python "%s" "%s" --verify',script,src))==0);
    dest=fullfile(root,name);
    c=init_params();
    if name=="reduced"
        c.iq_limit=.25; c.v_limit=10; c.v_pos=10; c.v_traj=10;
        c.hold_n=29990; c.x_soft=100;
    end
    motor_config(dest,c);
    assert(isequaln(jsondecode(fileread(fullfile(src,'params.json'))), ...
        jsondecode(fileread(fullfile(dest,'params.json')))));
    copyfile(fullfile(src,'r5'),fullfile(dest,'r5'));
    if name=="formal"
        copyfile(fullfile(src,'hdl'),fullfile(dest,'hdl'));
        assert(system(sprintf('python "%s" "%s" --seal',script,dest))==0);
    end
end
check_feedback(root);
disp('T06 MATLAB PASS');
end
