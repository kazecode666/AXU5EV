function check_feedback(root)
% 仅离线主机仿真。合成阈值不得导入正式交付。
c=init_params();
guard={'i_trip','v_trip','v_margin'};
assert(~any(isfield(c,guard)));
partial=c; partial.i_trip=1.5;
reject(root,partial);
check_profile(root,c);
c.i_trip=1.5; c.v_trip=100; c.v_margin=30;
for pair={'i_trip', 'v_trip','v_margin'}
    bad=c; bad.(pair{1})=0;
    reject(root,bad);
end
bad=c; bad.i_trip=2.01; reject(root,bad);
bad=c; bad.i_trip=1.2; reject(root,bad);
bad=c; bad.v_trip=49; reject(root,bad);
bad=c; bad.v_trip=500; reject(root,bad);
for name=["formal","reduced"]
    if name=="reduced"
        c.iq_limit=.25; c.v_limit=10; c.v_pos=10; c.v_traj=10;
        c.hold_n=29990; c.x_soft=100;
    end
    dest=fullfile(root,name+"_test");
    assert(~isfolder(dest));
    if name=="formal"
        cfg=motor_config(dest,init_params(),fullfile(root,'offline.txt'));
    else
        cfg=motor_config(dest,c);
    end
    original=jsondecode(fileread(fullfile(root,name,"params.json")));
    test=jsondecode(fileread(fullfile(dest,"params.json")));
    assert(~original.trip_ready && original.trip_q24==0);
    assert(all([original.i_trip original.v_trip original.v_margin]==0));
    assert(test.trip_ready && strcmp(test.protection_source,'offline-only'));
    test=rmfield(test,'protection_source');
    if name=="formal", test=rmfield(test,'protection_record'); end
    fields=[guard {'trip_ready','trip_q24'}];
    assert(isequaln(rmfield(original,fields),rmfield(test,fields)));
    assert(isequaln(cfg.FOC_Fixed_Config,axu5ev_experiment_parameters().FOC_Fixed_Config));
    copyfile(fullfile(root,name,"r5"),fullfile(dest,"r5"));
end
script=fullfile(fileparts(mfilename('fullpath')),'params.py');
for name=["formal","reduced","formal_test","reduced_test"]
    dest=fullfile(root,name);
    if name~="formal"
        copyfile(fullfile(root,"formal","hdl"),fullfile(dest,"hdl"));
        assert(system(sprintf('python "%s" "%s" --seal',script,dest))==0);
    end
    assert(system(sprintf('python "%s" "%s"',script,dest))==0);
end
end

function reject(root,bad)
try
    motor_config(fullfile(root,'invalid'),bad);
catch err
    assert(ismember(string(err.identifier),["MATLAB:assertion:failed","Motor:Range"]),err.message);
    return
end
error('Unsafe configuration accepted');
end

function check_profile(root,c)
file=fullfile(root,'offline.txt');
assert(~isfile(file));
lines=["AXU5EV-MBDL4-AN706-AQM30B2-parallel-ABI51X-v1"; string(jsonencode(c)); ...
    "offline:feedback"; "i_trip=1.5 Apeak"; "v_trip=100 mm/s"; "v_margin=30 mm/s"];
for k=0:9
    trial=lines;
    switch k
        case 0 % Missing file
        case 1, trial(end)=[];
        case 2, trial(1)="different bench";
        case 3, trial(2)="{}";
        case 4, trial(3)="";
        case 5, trial(4)="i_trip=1.5 Arms";
        case 6, trial(5)="v_trip=100 m/s";
        case 7, trial(6)="v_margin=0 mm/s";
        case 8, trial(4)="i_trip=2.1 Apeak";
        case 9, trial(5)="v_trip=49 mm/s";
    end
    if k>0, writelines(trial,file); end
    try
        motor_config(fullfile(root,'invalid'),c,file);
    catch err
        expected='Motor:Profile';
        if k>=8, expected='Motor:Range'; end
        assert(strcmp(err.identifier,expected),err.message);
        continue
    end
    error('Accepted invalid profile %d',k);
end
writelines(lines,file);
end
