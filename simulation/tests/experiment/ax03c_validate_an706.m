function result = ax03c_validate_an706(output_dir, source_file, golden_dir, extended)
% Compare the saved AN706 model with independent integer fixture calculations.
if nargin < 2, source_file = ''; end
if nargin < 3, golden_dir = ''; end
if nargin < 4, extended = false; end
assert(~isfolder(output_dir),'Choose a new AN706 validation directory.');
mkdir(output_dir);
root = fileparts(fileparts(fileparts(fileparts(mfilename('fullpath')))));
old_path = path;
old_folders = Simulink.fileGenControl('getConfig');
restore = onCleanup(@() restore_environment(old_path,old_folders)); %#ok<NASGU>
addpath(fullfile(root,'simulation','experiment','scripts'), ...
    fullfile(root,'simulation','experiment','pl'), ...
    fullfile(root,'simulation','experiment','parameters'));
Simulink.fileGenControl('set','CacheFolder',fullfile(output_dir,'cache'), ...
    'CodeGenFolder',fullfile(output_dir,'code'),'createDir',true);
[model,~,close_model] = axu5ev_experiment_pl_boundary('AN706_Preprocess',source_file); %#ok<ASGLU>

[signals,expected,marker] = fixtures(extended);
dt = 2e-8;
t = (0:size(signals{1},1)-1)'*dt;
dataset = Simulink.SimulationData.Dataset;
for k = 1:numel(signals)
    dataset{k} = timeseries(signals{k},t);
end
in = Simulink.SimulationInput(model);
in = in.setExternalInput(dataset);
in = in.setModelParameter('StopTime',sprintf('%.17g',t(end)), ...
    'SaveOutput','on','SaveTime','off','SaveFormat','Dataset','OutputSaveName','yout');
out = sim(in);
assert(out.yout.numElements==20,'Unexpected AN706 model output count.');
actual = cell(1,20);
for k = 1:numel(actual)
    actual{k} = samples_by_rows(out.yout{k}.Values.Data,numel(t),out.yout{k}.Values.IsTimeFirst);
end

% Retain the cycle trace even when a subsequent assertion fails.
write_vectors(fullfile(output_dir,'stimulus.hex'),signals);
write_vectors(fullfile(output_dir,'model_outputs.hex'),actual);
hits = find(actual{12});
assert(isequal(hits,expected.rows+3),'Result identity/strobe pipeline must take three sample steps.');
for k = [1:11 13]
    assert(isequal(actual{k}(hits,:),expected.values{k}), ...
        'AN706 comparison failed for output %d (%s vs %s).',k,class(actual{k}),class(expected.values{k}));
end
assert(isequal(find(actual{18}),marker.done(:)+1),'Unexpected calibration commit pulse.');
assert(isequal(find(actual{19}),marker.reject(:)+1),'Unexpected configuration rejection pulse.');
assert(isequal(find(actual{20}),marker.failed+1),'Unexpected calibration failure pulse.');
assert(all(actual{16}(marker.done+1)==uint16(1024)));
assert(isequal(actual{14}(marker.done+1,1:3),marker.phase_bias));
assert(isequal(actual{15}(marker.done+1,:),marker.version));
if extended
    assert(isequal(actual{16}(marker.count_rows),uint16([0; 1; 0; 0; 0; 0; 1; 0; 1023; 1024; 1024])));
    assert(isequal(actual{17}(marker.count_rows),logical([1;1;0;0;1;1;1;0;1;0;0])));
end
foc_checks = validate_foc(actual,marker.foc_rows+3,output_dir);

fixture_rows = [expected.rows double(actual{10}(hits)) double(actual{4}(hits)) ...
    double(actual{2}(hits)) double(actual{3}(hits)) double(actual{8}(hits))];
writematrix(fixture_rows,fullfile(output_dir,'frame_summary.csv'));
result = struct('status','PASS','cycle_rows',numel(t),'frame_rows',numel(hits), ...
    'latency_clocks',3,'qualified_calibration_frames',1024, ...
    'phase_bias_q16',marker.phase_bias,'valid_foc_frames',nnz(actual{8}(hits)),'foc',foc_checks, ...
    'domains',["signed_raw","ties_even","wide_product","saturation","per_channel_qualification", ...
    "zero_vdc","negative_vdc","same_frame_vdc","config_reject","atomic_calibration","calibration_clear"]);
if ~isempty(golden_dir)
    assert(strcmp(fileread(fullfile(output_dir,'stimulus.hex')), ...
        fileread(fullfile(golden_dir,'stimulus.hex'))),'Golden replay stimulus differs.');
    golden = readlines(fullfile(golden_dir,'model_outputs.hex'),EmptyLineRule='skip');
    candidate = readlines(fullfile(output_dir,'model_outputs.hex'),EmptyLineRule='skip');
    old = split(golden);
    new = split(candidate);
    assert(isequal(size(old),size(new)));
    widths = cellfun(@(value)size(value,2),actual);
    last = cumsum(widths);
    first = [1 last(1:end-1)+1];
    outports = find_system(model,'SearchDepth',1,'BlockType','Outport');
    port_numbers = cellfun(@str2double,get_param(outports,'Port'));
    [~,order] = sort(port_numbers);
    port_names = get_param(outports(order),'Name');
    for k = 1:numel(widths)
        columns = first(k):last(k);
        mismatch = old(:,columns) ~= new(:,columns);
        result.golden_ports(k) = struct('port',port_names{k}, ...
            'words_compared',numel(mismatch),'different_words',nnz(mismatch));
    end
    assert(~any([result.golden_ports.different_words]),'Golden model differs from the candidate.');
end
file = fopen(fullfile(output_dir,'numeric.json'),'w');
assert(file>=0);
cleanup_file = onCleanup(@() fclose(file)); %#ok<NASGU>
fprintf(file,'%s\n',jsonencode(result,PrettyPrint=true));
disp(result);
end

function values = samples_by_rows(data,count,time_first)
if ~time_first
    data = permute(data,[ndims(data),1:ndims(data)-1]);
end
values = reshape(data,count,[]);
end

function [u,expected,marker] = fixtures(extended)
% Imported port order matches AN706_Sampling and its generated DUT.
n = 4350;
if extended, n = 5420; end
u = {false(n,1),false(n,1),zeros(n,5,'int16'),zeros(n,1,'uint32'), ...
    zeros(n,1,'uint64'),false(n,1),zeros(n,1,'uint32'),zeros(n,5,'int32'), ...
    zeros(n,5,'int32'),false(n,5),false(n,1),false(n,1),false(n,1),false(n,1)};
expected.rows = zeros(0,1);
expected.values = {zeros(0,3,'int32'),zeros(0,1,'int32'),zeros(0,1,'uint32'), ...
    zeros(0,1,'int64'),false(0,3),false(0,1),false(0,1),false(0,1), ...
    zeros(0,1,'uint32'),zeros(0,1,'uint32'),zeros(0,1,'uint64'),false(0,1),zeros(0,5,'uint32')};
cfg = struct('bias',zeros(1,5,'int32'),'gain',zeros(1,5,'int32'), ...
    'enable',false(1,5),'version',zeros(1,5,'uint32'));

frame(2,[0 32767 -32768 -1 15000],true);
nominal_gain = int32([58182 -58182 58182 -58182 51200]);
config(6,7,[1000 -1000 1500 1200 0]*65536,nominal_gain,true(1,5));
frame(10,[1050 -975 1475 1190 15729],true);  % balanced, about 48 V
frame(14,[1050 -975 1495 1190 15729],true);  % C only changes
frame(18,[1050 -975 1495 32767 15729],true); % Idc rail does not gate FOC
frame(20,[1050 -975 1495 1190 10486],true);  % same currents, about 32 V
marker.foc_rows = [10 14 18 20];
frame(22,[1050 -975 1495 1190 0],true);     % measured valid zero
frame(26,[1050 -975 1495 1190 -1],true);    % negative bus voltage
frame(30,[1050 -975 1495 1190 15729],false);
frame(34,[1050 -975 1495 1190 15729],true); % old version on config edge
config(34,8,[1000 -1000 1500 1200 0]*65536,nominal_gain.*int32([-1 1 1 1 1]),true(1,5));
frame(38,[1050 -975 1495 1190 15729],true);
marker.reject = 43;
config(marker.reject,9,zeros(1,5),[1 1 1 1 -1],true(1,5),false);
frame(47,[1050 -975 -32768 1190 15729],true);
frame(51,[1050 -975 1495 1200 15729],true);

config(55,10,[32768 -32768 -32768 32768 1],[1 3 3 1 1],true(1,5));
frame(59,[1 0 -1 0 0],true); % +0.5, +1.5, -1.5, -0.5, and negative sub-LSB Vdc
config(63,11,[-2147483648 2147483647 -2147483648 2147483647 -2147483648], ...
    [2147483647 2147483647 -2147483648 -2147483648 2147483647],true(1,5));
frame(67,[32766 -32767 32766 -32767 32766],true); % signed difference exceeds 32 bits

config(71,12,zeros(1,5),[1 1 1 1 16777216],true(1,5));
for k = 1:4
    vdc_cases = [11 12 60 61];
    frame(71+4*k,[0 0 0 0 vdc_cases(k)],true);
end

config(92,21,zeros(1,5),nominal_gain,[false false false true true]);
u{11}(96) = true; u{7}(96) = uint32(40); u{14}(96:102) = true;
frame(100,[1234 -499 2400 1200 15729],true);
u{12}(102) = true;
marker.failed = [102;106];
u{11}(106) = true; % Zero-current permission absent.
u{11}(112) = true; u{7}(112) = uint32(42);
u{14}(112:end) = true;
frame(116,[1234 -499 2400 1200 15729],false);
frame(120,[1234 -499 32767 1200 15729],true);
for k = 1:1024
    odd = mod(k,2);
    frame(120+4*k,[1234+odd -500+2*odd 2400-odd 1200 15729],true);
end
marker.done = 120+4*1024;
marker.phase_bias = int32([1234.5 -499 2399.5]*65536);
marker.version = uint32([42 42 42 21 21]);
cfg.bias(1:3) = marker.phase_bias;
cfg.enable(1:3) = true;
cfg.version(1:3) = uint32(42);
frame(marker.done+4,[1235 -500 2400 1200 15729],true);
frame(marker.done+8,[1334 -449 2349 1200 15729],true);
u{13}(marker.done+12) = true;
cfg.enable(:) = false;
frame(marker.done+12,[1334 -449 2349 1200 15729],true);
frame(marker.done+16,[1334 -449 2349 1200 15729],true);

if extended
    codes = [2 -3 4 9 15729];
    config(4351,55,zeros(1,5),nominal_gain,true(1,5));
    u{14}(4351:4356) = false;
    u{14}(4352:4353) = true;
    u{11}(4352) = true;
    u{7}(4352) = uint32(56);
    for row = 4352:4354
        frame(row,codes,true,true);
    end
    frame(4355,codes,true);
    u{14}(4357:end) = true;
    u{11}([4357 4358 4360 4363 4366]) = true;
    u{7}([4357 4363 4366]) = uint32([57 58 61]);
    config(4358,99,zeros(1,5),[1 1 1 1 -1],true(1,5),false);
    frame(4358,codes,true,true);
    frame(4359,codes,true,true);
    u{12}(4360) = true;
    u{13}(4360) = true;
    config(4360,98,zeros(1,5),[1 1 1 1 1],true(1,5),false);
    cfg.enable(:) = false;
    frame(4360,codes,true);
    frame(4361,codes,true);
    config(4362,59,zeros(1,5),nominal_gain,true(1,5));
    frame(4364,codes,true,true);
    config(4364,60,zeros(1,5),nominal_gain,true(1,5));
    frame(4365,codes,true);
    for row = 4367:5390
        frame(row,codes,true,true);
    end
    cfg.bias(1:3) = int32(codes(1:3)*65536);
    cfg.version(1:3) = uint32(61);
    frame(5391,codes,true);
    frame(5392,codes+[0 0 1 0 0],true);
    marker.reject(end+1) = 4358;
    marker.failed = [marker.failed;4354;4360;4364];
    marker.done(end+1) = 5390;
    marker.phase_bias(end+1,:) = cfg.bias(1:3);
    marker.version(end+1,:) = cfg.version;
    marker.count_rows = [4353 4354 4355 4356 4358 4359 4360 4361 5390 5391 5392];
    % At 4354 the current row displays the count from the preceding edge.
    % The withdrawal edge leaves that count visible until the next row.
end

    function config(row,version,bias,gain,enabled,accept)
        if nargin<6, accept=true; end
        u{6}(row)=true;
        u{7}(row)=uint32(version);
        u{8}(row,:)=int32(bias);
        u{9}(row,:)=int32(gain);
        u{10}(row,:)=enabled;
        if accept
            cfg=struct('bias',int32(bias),'gain',int32(gain),'enable',logical(enabled), ...
                'version',repmat(uint32(version),1,5));
        end
    end

    function frame(row,codes,valid,inhibit_phases)
        if nargin < 4, inhibit_phases = false; end
        raw = int16(codes);
        id = uint32(mod(4294966796 + 500*numel(expected.rows),4294967296));
        tick = uint64(4294967296) + uint64(row);
        u{1}(row)=true; u{2}(row)=valid; u{3}(row,:)=raw;
        u{4}(row)=id; u{5}(row)=tick;

        % Compute the reference from an integer ratio. Truncation toward zero
        % followed by a signed nearest-even adjustment is independent of the
        % model's arithmetic-right-shift and low-bit implementation.
        numerator = (int64(raw)*65536-int64(cfg.bias)).*int64(cfg.gain);
        if ~valid, numerator(:)=0; end
        q = idivide(numerator,int64(65536),'fix');
        rem_abs = abs(numerator-q*65536);
        adjust = rem_abs>32768 | (rem_abs==32768 & bitand(q,int64(1))~=0);
        q(adjust & numerator>0) = q(adjust & numerator>0)+1;
        q(adjust & numerator<0) = q(adjust & numerator<0)-1;
        quality = valid & cfg.enable & raw>int16(-32768) & raw<int16(32767);
        if inhibit_phases, quality(1:3) = false; end
        amps = int32(q(1:4));
        amps_valid = quality(1:4) & q(1:4)>=-2147483648 & q(1:4)<=2147483647;
        vdc = uint32(q(5));
        volts_valid = quality(5) && numerator(5)>=0 && q(5)<=4294967295;
        foc = all(amps_valid(1:3)) && volts_valid && vdc>=12*2^24 && vdc<=60*2^24;
        row_values = {amps(1:3),amps(4),vdc,sum(int64(amps(1:3)),'native'),amps_valid(1:3), ...
            amps_valid(4),volts_valid,foc,uint32(foc)*vdc,id,tick,true,cfg.version};
        expected.rows(end+1,1) = row;
        for col = 1:numel(row_values)
            expected.values{col}(end+1,:) = row_values{col};
        end
    end
end

function result = validate_foc(measured,frame_rows,output_dir)
% Replay qualified AN706 outputs through the unchanged FOC boundary.
% Each active frame is preceded by a PI reset to isolate the input change.
[model,~,cleanup_model] = axu5ev_experiment_pl_boundary('FOC_DUT'); %#ok<ASGLU>
assert(all(measured{8}(frame_rows)) && ~measured{6}(frame_rows(3)), ...
    'The Idc-only fault must leave the FOC input eligible.');
currents = double(measured{1}(frame_rows,:))/2^24;
bus_voltage = double(measured{9}(frame_rows))/2^24;
assert(isequal(measured{9}(frame_rows),measured{3}(frame_rows)));
cases = 2:2:2*numel(frame_rows);
time = (0:cases(end)-1)'*1e-4;
values = zeros(numel(time),9);
values(:,1:3) = repelem(currents,2,1);
values(:,6:7) = repmat([-.15 .46],numel(time),1);
values(1:2:end,8) = 1;
values(:,9) = repelem(bus_voltage,2,1);

width = [32 32 32 40 40 32 32 1 32];
fraction = [24 24 24 32 24 24 24 0 24];
data = Simulink.SimulationData.Dataset;
for k = 1:9
    if k==8
        x = logical(values(:,k));
    else
        x = fi(values(:,k),k<8,width(k),fraction(k));
        values(:,k) = double(x); % export exact Q words represented by the fixture
    end
    data{k} = timeseries(x,time);
end
in = Simulink.SimulationInput(model);
in = in.setExternalInput(data);
ports = find_system(model,'SearchDepth',1,'BlockType','Inport');
for port = ports(:)'
    in = in.setBlockParameter(port{1},'SampleTime','0.0001');
    in = in.setBlockParameter(port{1},'Interpolate','off');
end
in = in.setModelParameter('SaveOutput','on','OutputSaveName','yout','SaveFormat','Dataset', ...
    'StopTime',num2str(time(end),17),'SampleTimeConstraint','Unconstrained','SolverType','Fixed-step', ...
    'Solver','FixedStepDiscrete','FixedStep','0.0001','Decimation','1', ...
    'OutputOption','SpecifiedOutputTimes','OutputTimes',mat2str(time.',17));
out = sim(in);
observations = zeros(numel(time),7);
raw_observations = strings(numel(time),4);
for k = 1:7
    x = out.yout{k}.Values;
    assert(numel(x.Time)==numel(time) && all(abs(x.Time-time)<1e-14));
    observations(:,k) = double(squeeze(x.Data));
    if k>3
        raw_observations(:,k-3) = string(cellstr(dec2hex(typecast(storedInteger(x.Data(:)),'uint64'),16)));
    end
end
% theta=0 makes Park the identity. Compare the two measured axes against
% the full three-input Clarke formula, including the unbalanced C case.
reference = [(2*currents(:,1)-currents(:,2)-currents(:,3))/3, ...
    (currents(:,2)-currents(:,3))/sqrt(3)];
clarke_error = max(abs(observations(cases,4:5)-reference),[],'all');
assert(clarke_error<1e-9,'Clark/Park result differs from the three-input reference.');
assert(~isequal(observations(2,1:5),observations(4,1:5)),'The C phase must affect control.');
assert(isequal(observations(4,:),observations(6,:)),'Idc changed the FOC/SVPWM result.');
assert(isequal(observations(6,4:5),observations(8,4:5)), ...
    'Vdc changed the measured current axes.');
assert(~isequal(observations(6,1:3),observations(8,1:3)), ...
    'The same-phase Vdc change must reach duty calculation.');
assert(norm(observations(8,6:7)) < norm(observations(6,6:7)), ...
    'The lower Vdc must lower the dq voltage limit in this fixture.');
case_rows = [frame_rows(:) double(measured{10}(frame_rows)) currents bus_voltage observations(cases,:)];
case_names = {'result_step','sample_id','ia_A','ib_A','ic_A','vdc_V', ...
    'duty_u','duty_v','duty_w','id_A','iq_A','ud_V','uq_V'};
writetable(array2table(case_rows,VariableNames=case_names),fullfile(output_dir,'foc_cases.csv'));
writematrix([time values observations(:,1:3)],fullfile(output_dir,'foc_model.csv'));
stream=fopen(fullfile(output_dir,'foc_dq_vectors.hex'),'w');
assert(stream>=0);
cleanup_file=onCleanup(@() fclose(stream)); %#ok<NASGU>
fprintf(stream,'%s\n',join(raw_observations,'',2));
result = struct('model_frames',numel(time),'active_cases',numel(cases), ...
    'clarke_max_error_A',clarke_error,'idc_invariant',true, ...
    'c_phase_changes_dq_and_duty',true,'vdc_changes_limiter_and_duty',true);
end

function write_vectors(file,ports)
stream=fopen(file,'w');
assert(stream>=0);
done=onCleanup(@() fclose(stream)); %#ok<NASGU>
n=size(ports{1},1);
columns=strings(n,0);
for port = ports
    value=port{1};
    columns=[columns,hex_columns(value)]; %#ok<AGROW>
end
for k=1:n
    fprintf(stream,'%s\n',join(columns(k,:), ' '));
end
end

function result = hex_columns(value)
kind=class(value);
shape=size(value);
if islogical(value)
    result=string(uint8(value));
    return
end
digits=str2double(regexp(kind,'\d+','match','once'))/4;
if startsWith(kind,'int')
    value=typecast(value(:),['u' kind]);
else
    value=value(:);
end
result=reshape(string(cellstr(dec2hex(value,digits))),shape);
end

function restore_environment(old_path,old_folders)
path(old_path);
Simulink.fileGenControl('setConfig','config',old_folders);
end
