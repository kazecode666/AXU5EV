function ax03c_build_an706_blocks(source, destination, images)
% Migrate a saved T3 model to the block-based AD7606 source.
% The input file must have a distinct name from any open user model.
assert(~isfile(destination), 'Choose a new destination model.');
[~, model] = fileparts(source);
[~, target] = fileparts(destination);
assert(~bdIsLoaded(model) && ~bdIsLoaded(target));
load_system(source);
model_handle = get_param(model, 'Handle');
cleanup = onCleanup(@() close_system(model_handle, 0)); %#ok<NASGU>
if nargin == 3
    print_system(model, images, 'before');
end
pre = [model '/AN706_Sampling/AN706_Preprocess'];
replace(pre, 'Calibrate_Offsets', @calibration);
replace(pre, 'Scale_Channels', @scaling);
replace(pre, 'Three_Phase_Currents', @phase_currents);
replace(pre, 'DC_Bus_Measurements', @bus_measurements);
replace(pre, 'FOC_Qualification', @qualification);
area(pre, '五路定点换算与三级流水', [645 15 980 407]);
area(pre, '三相零偏与活动系数', [210 195 545 665]);
area(pre, '三相电流与直流母线', [1035 15 1360 425]);
area(pre, '同帧控制资格', [1510 75 1830 280]);
subsystems = find_system(pre, 'BlockType', 'SubSystem', 'LinkStatus', 'none');
for k = 1:numel(subsystems)
    set_param(subsystems{k}, 'ContentPreviewEnabled', 'off');
end

current = find_system(model, 'SearchDepth', 1, 'RegExp', 'on', 'Name', '^Current_');
% T3 has dedicated, unbranched Current nets. Remove each once at its source.
for k = 1:numel(current)
    lines = get_param(current{k}, 'LineHandles');
    for line = lines.Outport(:)'
        dst = get_param(line, 'DstBlockHandle');
        assert(isscalar(dst) && ismember(getfullname(dst), current));
        delete_line(line);
    end
end
for k = 1:numel(current)
    delete_block(current{k});
end
annotations = find_system(model, 'FindAll', 'on', 'SearchDepth', 1, 'Type', 'annotation');
for h = annotations(:)'
    pos = get_param(h, 'Position');
    if pos(1) < 60 && pos(2) < 100
        delete(get_param(h, 'Object'));
    elseif pos(1) < 60 && pos(2) > 900
        set_param(h, 'Position', pos - [0 905 0 905], 'FontSize',16,'FontWeight','bold');
    end
end
detachConfigSet(model, 'HDL_Current_Sampling');
% Reuse the vacated left column. Keep all public control layout coordinates.
sampling = [model '/AN706_Sampling'];
set_param(sampling,'Position',[265 76 505 894],'FontSize',16);
ports = get_param(sampling,'PortHandles');
for p = ports.Inport(:)'
    src = get_param(get_param(p,'Line'),'SrcBlockHandle');
    xy = get_param(p,'Position');
    set_param(src,'Position',[100 xy(2)-7 130 xy(2)+7]);
end
for p = ports.Outport(:)'
    dst = get_param(get_param(p,'Line'),'DstBlockHandle');
    xy = get_param(p,'Position');
    set_param(dst,'Position',[680 xy(2)-7 710 xy(2)+7]);
end
save_system(model, destination);
if nargin == 3
    print_system(target, images, 'after');
end
end

function calibration(s)
in = ports(s, ["sample_strobe","raw_valid","raw_code","config_apply","config_version", ...
    "bias_seed_q16","gain_seed_q24","channel_enable","cal_start","cal_abort","cal_clear","zero_current"]);
commands = subsystem(s,'Calibration_commands',[215 220 420 560]);
command_logic(commands);
accumulator = subsystem(s,'Mean_of_1024_frames',[570 95 815 335]);
accumulate(accumulator);
snapshot = subsystem(s,'Active_coefficients',[1045 85 1275 545]);
coefficients(snapshot);
cmd = get_param(commands,'PortHandles');
acc = get_param(accumulator,'PortHandles');
cfg = get_param(snapshot,'PortHandles');
stop = cmd.Outport(1);
apply = cmd.Outport(2);
start = cmd.Outport(3);
done = acc.Outport(3);
busy = state(s,'Cal_busy','false',[760 655]);
busy_or_start = logic(s,'Busy_or_new_attempt','OR',[busy start],[350 655]);
end_attempt = logic(s,'Cancel_apply_or_complete','OR',[stop done],[355 725]);
stay = logic(s,'Keep_calibrating','NOT',end_attempt,[505 725]);
set_state(s,busy,logic(s,'Next_busy','AND',[busy_or_start stay],[635 655]));
clear_count = logic(s,'Reset_count','OR',[stop start],[435 165]);
attempt = hold_sample(s,'Attempt_version',in(5),start,'uint32(0)',[600 455]);
publish(s,'cal_busy',busy,[865 655]);
publish(s,'active_gain_q24',cfg.Outport(2),[1320 160]);
publish(s,'cal_done_raw',done,[865 280]);
busy_command = receive(s,'cal_busy',[105 515]);
busy_snapshot = receive(s,'cal_busy',[935 445]);
active_gain = receive(s,'active_gain_q24',[105 560]);
set_param(get_param(active_gain,'Parent'),'Position',[55 570 195 598]);
completed = receive(s,'cal_done_raw',[935 365]);
set_param(get_param(completed,'Parent'),'Position',[902 347 1021 375]);
wire(s,[in([4 7 8 9 10 11 12]) busy_command active_gain],cmd.Inport);
wire(s,[in(1:3) cmd.Outport(4) start clear_count],acc.Inport);
wire(s,[in([6 7 8 5]) apply completed acc.Outport(1) attempt in(11) busy_snapshot in(9)],cfg.Inport);
outputs(s,["active_bias","active_gain","active_enable","active_version","cal_count","cal_busy", ...
    "cal_done","config_rejected","cal_failed"],[cfg.Outport acc.Outport(2) busy ...
    delay(s,'Done_pulse',done,'false',[1050 590]) ...
    delay(s,'Reject_pulse',cmd.Outport(5),'false',[1050 685]) ...
    delay(s,'Failed_pulse',cmd.Outport(6),'false',[1050 780])],1490,90);
align_outputs(s,["active_bias","active_gain","active_enable","active_version","cal_count", ...
    "cal_busy","cal_done","config_rejected","cal_failed"],[124 189 369 462 269 662 597 692 787],1490);
area(s,'命令及配置优先级',[185 185 445 595]);
area(s,'三相合格帧累计',[550 60 845 370]);
area(s,'活动系数与资格',[1020 50 1300 560]);
area(s,'校准运行状态',[325 615 845 785]);
end

function command_logic(s)
in = ports(s, ["config_apply","gain_seed_q24","channel_enable","cal_start", ...
    "cal_abort","cal_clear","zero_current","cal_busy","active_gain_q24"]);
seed_gain = split(s,'Requested_gains',in(2),5,[170 75 185 305]);
seed_enable = split(s,'Requested_enables',in(3),5,[290 110 305 340]);
for k = 1:5
    y = 55 + 100*(k-1);
    if k == 5, relation = '>'; else, relation = '~='; end
    gain_ok = cmp(s,"Gain_allowed_CH"+k,seed_gain(k),relation,'0',[410 y]);
    disabled = logic(s,"Disabled_CH"+k,'NOT',seed_enable(k),[410 y+47]);
    config_ok(k) = logic(s,"Config_ok_CH"+k,'OR',[gain_ok disabled],[555 y+16]); %#ok<AGROW>
end
all_config = logic(s,'Config_ok_all','AND',config_ok,[690 260]);
no_permit = logic(s,'Permit_withdrawn','NOT',in(7),[185 575]);
withdraw = logic(s,'Abort_if_busy','AND',[in(8) no_permit],[315 575]);
cancel = logic(s,'Clear_abort_or_withdraw','OR',[in(6) in(5) withdraw],[450 575]);
allow = logic(s,'Commands_allowed','NOT',cancel,[585 575]);
apply = logic(s,'Apply_requested','AND',[allow in(1)],[735 530]);
commit = logic(s,'Apply_accepted','AND',[apply all_config],[880 475]);
invalid = logic(s,'Config_invalid','NOT',all_config,[810 325]);
rejected = logic(s,'Apply_rejected','AND',[apply invalid],[990 385]);
no_apply = logic(s,'No_config_apply','NOT',in(1),[185 680]);
no_start = logic(s,'No_cal_start','NOT',in(4),[315 680]);
start = logic(s,'Start_requested','AND',[allow no_apply in(4)],[735 680]);
gains = split(s,'Active_phase_gains',in(9),[1 1 1 2],[180 775 195 910]);
for k = 1:3
    gain_on(k) = cmp(s,"Gain_nonzero_CH"+k,gains(k),'~=','0',[365 745+54*k]); %#ok<AGROW>
end
terminators(s,gains(4),[245 905]);
can_start = logic(s,'Start_permitted','AND',[in(7) gain_on],[550 838]);
start_ok = logic(s,'Start_accepted','AND',[start can_start],[880 680]);
sample_window = logic(s,'Sample_window','AND',[allow no_apply no_start in(8)],[880 785]);
stop = logic(s,'Stop_or_apply','OR',[cancel commit],[1020 535]);
interrupt = logic(s,'Interrupt_running','AND',[stop in(8)],[1155 545]);
bad_start = logic(s,'Start_denied','NOT',can_start,[755 930]);
denied = logic(s,'Reject_start','AND',[start bad_start],[935 930]);
failed = logic(s,'Calibration_failed','OR',[interrupt denied],[1260 895]);
outputs(s,["stop_or_apply","apply_accepted","start_accepted","sample_window","rejected","failed"], ...
    [stop commit start_ok sample_window rejected failed],1415,145);
area(s,'手工配置检查',[150 18 825 535]);
area(s,'清除、撤回与命令优先级',[155 540 955 755]);
area(s,'启动许可与退出状态',[155 760 1350 1000]);
end

function accumulate(s)
in = ports(s,["sample_strobe","raw_valid","raw_code","sample_window","start_accepted","reset_count"]);
phase = split(s,'Raw_CH123_and_bus',in(3),[1 1 1 2],[170 90 185 225]);
for k = 1:3
    y = 90+100*(k-1);
    lo = cmp(s,"Not_negative_rail_CH"+k,phase(k),'~=','-32768',[280 y]);
    hi = cmp(s,"Not_positive_rail_CH"+k,phase(k),'~=','32767',[280 y+42]);
    qualified(k) = logic(s,"In_range_CH"+k,'AND',[lo hi],[430 y+16]); %#ok<AGROW>
end
terminators(s,phase(4),[230 340]);
take = logic(s,'Accumulate_sample','AND',[in(1:2) in(4) qualified],[575 170]);
publish(s,'capture_three',take,[685 172]);

count = state(s,'Frame_count','uint16(0)',[1160 430]);
total = state(s,'Sum_CH123','zeros(3,1,''int32'')',[1160 685]);
publish(s,'count',count,[1260 430]);
publish(s,'sum_CH123',total,[1260 685]);
old_count = receive(s,'count',[395 416]);
old_total = receive(s,'sum_CH123',[395 657]);
inc = sum_block(s,'Add_frame',[old_count constant(s,'One','uint16(1)',[400 465])], ...
    '++','uint16',[565 430]);
last = cmp(s,'Reached_1024',inc,'==','1024',[730 360]);
done = logic(s,'Calibration_complete','AND',[receive(s,'capture_three',[715 307]) last],[925 350]);
count_hold = select(s,'Count_or_hold',inc,receive(s,'capture_three',[680 462]),old_count,[820 440]);
zero_count = constant(s,'Zero_count','uint16(0)',[895 405]);
set_state(s,count,select(s,'Count_or_clear',zero_count,in(6),count_hold,[1020 430]));

raw_three = join(s,'Raw_CH123',phase(1:3),[200 680]);
wide = cast(s,'Raw_s32',raw_three,'int32',[300 692]);
add = sum_block(s,'Accumulate_CH123',[old_total wide],'++','int32',[565 680]);
mean_q16 = shift(s,'Mean_bias_Q16',add,6,[725 598]);
sum_hold = select(s,'Sum_or_hold',add,receive(s,'capture_three',[680 724]),old_total,[820 685]);
zero_sum = constant(s,'Zero_CH123','zeros(3,1,''int32'')',[890 635]);
set_state(s,total,select(s,'Sum_or_restart',zero_sum,in(5),sum_hold,[1020 685]));
outputs(s,["bias_for_commit","cal_count","completed"],[mean_q16 count done],1395,175);
area(s,'三相同时合格且未满幅',[135 20 790 363]);
area(s,'样本计数与第 1024 帧',[367 385 1245 555]);
area(s,'三相累加及 Q16 零偏',[175 575 1245 795]);
end

function coefficients(s)
in = ports(s,["bias_seed_q16","gain_seed_q24","channel_enable","config_version","apply_accepted", ...
    "calibration_complete","bias_for_commit","attempt_version","cal_clear","cal_busy","cal_start"]);
bias = state(s,'Bias_Q16','zeros(5,1,''int32'')',[970 110]);
gain = state(s,'Gain_Q24','zeros(5,1,''int32'')',[970 300]);
version = state(s,'Version','zeros(5,1,''uint32'')',[970 490]);
enabled = state(s,'Enable','false(5,1)',[970 705]);
fields = ["bias","version","enable","gain"];
registered = [bias version enabled gain];
for k = 1:numel(fields)
    xy = get_param(get_param(registered(k),'Parent'),'Position');
    publish(s,fields(k),registered(k),xy(1:2)+[95 43]);
end
old_bias = receive(s,'bias',[180 115]);
old_gain = receive(s,'gain',[480 330]);
old_ver = receive(s,'version',[180 485]);
set_param(get_param(old_ver,'Parent'),'Position',[150 485 235 513]);
old_en = receive(s,'enable',[180 685]);
phase_on = constant(s,'Enable_CH123','true(3,1)',[365 645]);
bias_cal = merge_phases(s,'Calibrated_bias',old_bias,in(7),[310 110]);
version_3 = join(s,'Attempt_version_CH123',repmat(in(8),1,3),[155 400]);
version_cal = merge_phases(s,'Calibrated_version',old_ver,version_3,[310 490]);
enabled_cal = merge_phases(s,'Calibrated_enable',old_en,phase_on,[310 710]);
version_5 = join(s,'Requested_versions',repmat(in(4),1,5),[560 400]);
set_state(s,bias,update_config(s,'Bias',in(1),old_bias,bias_cal,in(5),in(6),110));
set_state(s,gain,select(s,'Gain_apply_or_hold',in(2),in(5),old_gain,[760 300]));
set_state(s,version,update_config(s,'Version',version_5,old_ver,version_cal,in(5),in(6),490));
all_off = constant(s,'All_disabled','false(5,1)',[710 637]);
next_en = update_config(s,'Enable',in(3),old_en,enabled_cal,in(5),in(6),680);
set_state(s,enabled,select(s,'Clear_enables',all_off,in(9),next_en,[865 705]));
inhibit = logic(s,'Block_phases','OR',in(10:11),[290 855]);
pass = logic(s,'Pass_phases','NOT',inhibit,[425 855]);
yes = constant(s,'Keep_bus_enables','true',[455 920]);
mask = join(s,'Phase_enable_mask',[repmat(pass,1,3) repmat(yes,1,2)],[575 865]);
gated = logic(s,'Mask_phase_enables','AND',[receive(s,'enable',[615 820]) mask],[775 865]);
effective = select(s,'Clear_output_enables',all_off,in(9),gated,[970 865]);
outputs(s,["active_bias","active_gain","active_enable","active_version"], ...
    [bias gain effective version],1210,230);
area(s,'零偏寄存与三相原子提交',[145 50 1165 225]);
area(s,'五路增益寄存',[445 260 1165 365]);
area(s,'五路配置版本寄存',[125 370 1165 590]);
area(s,'通道使能寄存与三相资格屏蔽',[140 620 1165 985]);
end

function q = merge_phases(s,name,previous,phase,xy)
p = split(s,name+"_existing",previous,[3 2],[xy+[-52 -10] xy+[-40 55]]);
terminators(s,p(1),xy+[0 -65]);
q = join(s,name,[phase p(2)],xy+[140 -22]);
end

function q = update_config(s,name,manual,old,calibrated,commit,done,y)
q = select(s,[name '_cal_or_hold'],calibrated,done,old,[645 y]);
q = select(s,[name '_apply_priority'],manual,commit,q,[760 y]);
end

function scaling(s)
in = ports(s, ["sample_strobe","raw_valid","raw_code","sample_id","sample_tick", ...
    "active_bias_q16","active_gain_q24","active_enable","active_version"]);
for k = [3 6 7 8]
    vector{k} = split(s, "Split_"+k, in(k), 5, [165 70+78*k 180 126+78*k]); %#ok<AGROW>
    set_param(s+"/Split_"+k,'ShowName','off');
end
strobe_a = delay(s,'Strobe_A',in(1),'false',[320 70]);
strobe_b = delay(s,'Strobe_B',strobe_a,'false',[505 70]);
strobe_q = delay(s,'Strobe_result',strobe_b,'false',[690 70]);
names = ["CH1_Ia","CH2_Ib","CH3_Ic","CH4_Idc","CH5_Vdc"];
for k = 1:5
    y = 160+140*(k-1);
    lane = subsystem(s,names(k),[475 y 755 y+110]);
    scale_lane(lane,k==5);
    p = get_param(lane,'PortHandles');
    wire(s,[vector{3}(k) vector{6}(k) vector{7}(k) vector{8}(k) in(2) in(1) strobe_a strobe_b],p.Inport);
    value(k) = p.Outport(1); %#ok<AGROW>
    quality(k) = p.Outport(2); %#ok<AGROW>
end
meta = subsystem(s, 'Frame_metadata', [475 895 755 1020]);
mi = ports(meta, ["sample_id","sample_tick","active_version","sample_strobe","strobe_A","strobe_B"]);
meta_names = ["Sample_id","Sample_tick","Config_version"];
ic = ["uint32(0)","uint64(0)","zeros(5,1,'uint32')"];
for k = 1:3
    y = 105*k;
    a = hold_sample(meta,meta_names(k)+"_A",mi(k),mi(4),ic(k),[230 y]);
    b = hold_sample(meta,meta_names(k)+"_B",a,mi(5),ic(k),[480 y],250);
    metadata(k) = hold_sample(meta,meta_names(k)+"_result",b,mi(6),ic(k),[730 y],500); %#ok<AGROW>
end
outputs(meta,["result_id","result_tick","result_version"],metadata,1550,105);
align_outputs(meta,["result_id","result_tick","result_version"],[120 225 330],1550);
p = get_param(meta,'PortHandles');
wire(s,[in([4 5 9 1]) strobe_a strobe_b],p.Inport);
outputs(s,["rounded_q24","quality","result_id","result_tick","result_strobe","result_version"], ...
    [join(s,'Rounded_Q24_CH1_to_CH5',value,[880 340]) join(s,'Quality_CH1_to_CH5',quality,[980 530]) ...
    p.Outport(1:2) strobe_q p.Outport(3)],1190,145);
align_outputs(s,["rounded_q24","quality","result_id","result_tick","result_strobe","result_version"], ...
    [372 562 916 958 84 999],1190);
area(s,'五路并行换算',[435 120 795 850]);
area(s,'帧编号、时间戳与配置版本',[430 855 810 1055]);
end

function scale_lane(s, voltage)
in = ports(s, ["raw_code_s16","bias_q16_s32","gain_q24_s32","channel_enable", ...
    "raw_valid","sample_strobe","strobe_A","strobe_B"]);
s33 = 'fixdt(1,33,0)';
raw = cast(s,'Extend_raw_s33',in(1),s33,[180 55]);
raw_q16 = shift(s,'Raw_Q16',raw,16,[305 55]);
delta = sum_block(s,'Subtract_bias_s33',[raw_q16 in(2)],'+-',s33,[445 65]);
zero = constant(s,'Zero_delta','fi(0,1,33,0)',[420 165]);
delta = select(s,'Zero_on_missing_raw',delta,in(5),zero,[565 65]);
da = hold_sample(s,'Delta_A_s33',delta,in(6),'fi(0,1,33,0)',[705 65]);
ga = hold_sample(s,'Gain_A_s32',in(3),in(6),'int32(0)',[705 175]);
lo = cmp(s,'Not_negative_rail',in(1),'~=','-32768',[190 250]);
hi = cmp(s,'Not_positive_rail',in(1),'~=','32767',[190 300]);
valid = logic(s,'Raw_qualified','AND',[in(4:5) lo hi],[435 280]);
va = hold_sample(s,'Quality_A',valid,in(6),'false',[705 285]);
product = basic(s,'Product_s64','simulink/Math Operations/Product',[955 78 1005 128], ...
    'OutDataTypeStr','int64','RndMeth','Floor','SaturateOnIntegerOverflow','off');
p = get_param(product,'PortHandles');
wire(s,[da ga],p.Inport);
pb = hold_sample(s,'Product_B_s64',p.Outport,in(7),'int64(0)',[1110 100]);
vb = hold_sample(s,'Quality_B',va,in(7),'false',[1110 285]);
rounder = subsystem(s,'Round_ties_even',[1380 70 1565 125]);
ri = ports(rounder,"product_s64");
lower = shift(rounder,'Arithmetic_right_16',ri,-16,[180 55]);
fraction = bit_slice(rounder,'Low_16_bits',ri,15,0,[175 155]);
half = cmp(rounder,'Exactly_half',fraction,'==','32768',[350 160]);
over = cmp(rounder,'Above_half',fraction,'>','32768',[350 230]);
low_u1 = bit_slice(rounder,'Quotient_parity',ri,16,16,[340 80]);
odd = cmp(rounder,'Odd_quotient',low_u1,'~=','0',[490 80]);
tie = logic(rounder,'Odd_half_tie','AND',[half odd],[630 155]);
increment = logic(rounder,'Round_up','OR',[over tie],[770 190]);
rounded = sum_block(rounder,'Rounded_Q24',[lower cast(rounder,'Increment_s64',increment,'int64',[895 185])], ...
    '++','int64',[1020 90]);
outputs(rounder,"rounded_q24",rounded,1155);
area(rounder,'算术右移、半位判断与就近偶数',[135 14 1090 278]);
p = get_param(rounder,'PortHandles');
wire(s,pb,p.Inport);
if voltage
    nonnegative = cmp(s,'Nonnegative_before_rounding',pb,'>=','0',[1380 235]);
    vb = logic(s,'Voltage_qualified','AND',[vb nonnegative],[1515 285]);
end
out = [hold_sample(s,'Result_Q24_s64',p.Outport,in(8),'int64(0)',[1680 100]), ...
    hold_sample(s,'Result_quality',vb,in(8),'false',[1680 285])];
outputs(s,["rounded_q24","quality"],out,1920,185);
area(s,'A 级：锁存差值、增益及资格',[140 12 885 375]);
area(s,'B 级：有符号乘积',[925 12 1300 375]);
area(s,'结果级：舍入及保持',[1340 12 1845 375]);
end

function phase_currents(s)
in = ports(s,["rounded_q24","quality"]);
v = split(s,'Rounded_CH1_to_CH5',in(1),5,[145 45 160 260]);
q = split(s,'Quality_CH1_to_CH5',in(2),5,[260 85 275 300]);
names = ["Ia","Ib","Ic"];
for k = 1:3
    y = 55+120*(k-1);
    [current(k),valid(k)] = limit(s,names(k),v(k),q(k),false,y); %#ok<AGROW>
    wide(k) = cast(s,names(k)+"_s64",current(k),'int64',[850 y]); %#ok<AGROW>
end
terminators(s,[v(4:5) q(4:5)],[305 385]);
sum_q24 = sum_block(s,'I_sum_Q24_s64',wide,'+++','int64',[1010 340]);
outputs(s,["current_q24","i_sum_q24","phase_valid"], ...
    [join(s,'Measured_CH123',current,[1020 85]) sum_q24 join(s,'Valid_CH123',valid,[1120 240])],1260,118);
area(s,'三相直接测量、限幅及诊断和',[335 15 1180 405]);
end

function bus_measurements(s)
in = ports(s,["rounded_q24","quality"]);
v = split(s,'Rounded_CH1_to_CH5',in(1),5,[145 45 160 260]);
q = split(s,'Quality_CH1_to_CH5',in(2),5,[260 85 275 300]);
terminators(s,[v(1:3) q(1:3)],[300 370]);
[idc,iq] = limit(s,"Idc",v(4),q(4),false,75);
[vdc,vq] = limit(s,"Vdc",v(5),q(5),true,240);
outputs(s,["idc_q24","vdc_q24","idc_valid","vdc_valid"],[idc vdc iq vq],885,85);
area(s,'母线电流与母线电压分别限幅',[335 20 835 335]);
end

function [value, valid] = limit(s, name, rounded, quality, unsigned, y)
if unsigned
    type = 'uint32';
    lo = '0';
    hi = '4294967295';
else
    type = 'int32';
    lo = '-2147483648';
    hi = '2147483647';
end
b = basic(s,name+"_Q24","simulink/Signal Attributes/Data Type Conversion", ...
    [420 y 480 y+28],'OutDataTypeStr',type,'SaturateOnIntegerOverflow','on','RndMeth','Floor');
p = get_param(b,'PortHandles');
wire(s,rounded,p.Inport);
value = p.Outport;
above = cmp(s,name+"_at_least_min",rounded,'>=',lo,[375 y+42]);
below = cmp(s,name+"_at_most_max",rounded,'<=',hi,[535 y+42]);
valid = logic(s,name+"_valid",'AND',[quality above below],[715 y+42]);
end

function qualification(s)
in = ports(s,["phase_valid","vdc_valid","vdc_q24"]);
phases = split(s,'Valid_CH123',in(1),3,[160 42 175 130]);
lo = cmp(s,'Vdc_at_least_12V',in(3),'>=','201326592',[250 175]);
hi = cmp(s,'Vdc_at_most_60V',in(3),'<=','1006632960',[250 238]);
valid = logic(s,'FOC_frame_valid','AND',[phases in(2) lo hi],[485 120]);
zero = constant(s,'Zero_Vdc','uint32(0)',[480 270]);
vdc = select(s,'Qualified_Vdc',in(3),valid,zero,[680 210]);
outputs(s,["foc_valid","foc_vdc_q24"],[valid vdc],850,135);
area(s,'三相资格与同帧电压包络',[125 12 770 327]);
end

function replace(s,name,build)
block = [s '/' name];
old = get_param(block,'PortHandles');
position = get_param(block,'Position');
incoming = zeros(size(old.Inport));
outgoing = cell(size(old.Outport));
for k = 1:numel(old.Inport)
    incoming(k) = get_param(get_param(old.Inport(k),'Line'),'SrcPortHandle');
    delete_line(s,incoming(k),old.Inport(k));
end
for k = 1:numel(old.Outport)
    outgoing{k} = get_param(get_param(old.Outport(k),'Line'),'DstPortHandle');
    for dst = outgoing{k}(:)'
        delete_line(s,old.Outport(k),dst);
    end
end
delete_block(block);
subsystem(s,name,position);
build(block);
new = get_param(block,'PortHandles');
wire(s,incoming,new.Inport);
for k = 1:numel(new.Outport)
    wire(s,repmat(new.Outport(k),size(outgoing{k})),outgoing{k});
end
end

function name = subsystem(s,name,position)
name = basic(s,name,'built-in/Subsystem',position);
end

function b = basic(s,name,library,position,varargin)
b = char(s+"/"+name);
add_block(library,b,'Position',position,varargin{:});
end

function p = ports(s,names)
p = zeros(1,numel(names));
for k = 1:numel(names)
    b = basic(s,names(k),'built-in/Inport',[35 45*k 65 45*k+14],'Port',num2str(k));
    h = get_param(b,'PortHandles');
    p(k) = h.Outport;
end
end

function outputs(s,names,src,x,spacing)
if nargin < 5, spacing = 55; end
for k = 1:numel(names)
    y = 45+spacing*(k-1);
    b = basic(s,names(k),'built-in/Outport',[x y x+30 y+14],'Port',num2str(k));
    p = get_param(b,'PortHandles');
    wire(s,src(k),p.Inport);
end
end

function align_outputs(s,names,centres,x)
for k = 1:numel(names)
    y = centres(k);
    set_param(s+"/"+names(k),'Position',[x y-7 x+30 y+7]);
end
end

function wire(s,src,dst)
assert(numel(src)==numel(dst));
for k = 1:numel(dst)
    add_line(s,src(k),dst(k),'autorouting','on');
end
end

function p = block(s,name,library,xy,src,varargin)
b = basic(s,name,library,[xy xy+[64 28]],varargin{:});
h = get_param(b,'PortHandles');
wire(s,src,h.Inport);
p = h.Outport;
end

function p = split(s,name,src,width,pos)
b = basic(s,name,'built-in/Demux',pos,'Outputs',mat2str(width),'DisplayOption','bar');
h = get_param(b,'PortHandles');
wire(s,src,h.Inport);
p = h.Outport(:)';
end

function p = join(s,name,src,xy)
b = basic(s,name,'built-in/Mux',[xy xy+[12 62]],'Inputs',num2str(numel(src)),'DisplayOption','bar');
h = get_param(b,'PortHandles');
wire(s,src,h.Inport);
p = block(s,name+"_column",'simulink/Math Operations/Reshape',xy+[35 18],h.Outport, ...
    'OutputDimensionality','Column vector (2-D)','ShowName','off');
end

function terminators(s,src,xy)
for k = 1:numel(src)
    label = "Unused_"+string(get_param(src(k),'PortNumber'))+"_"+xy(2)+"_"+k;
    pos = xy+[0 30*k];
    b = basic(s,label,'built-in/Terminator',[pos pos+[20 20]]);
    h = get_param(b,'PortHandles');
    wire(s,src(k),h.Inport);
end
end

function p = cast(s,name,src,type,xy)
p = block(s,name,'simulink/Signal Attributes/Data Type Conversion',xy,src, ...
    'OutDataTypeStr',type,'RndMeth','Floor','SaturateOnIntegerOverflow','off');
end

function p = shift(s,name,src,n,xy)
if n < 0, direction = 'Right'; else, direction = 'Left'; end
p = block(s,name,'simulink/Logic and Bit Operations/Shift Arithmetic',xy,src, ...
    'BitShiftDirection',direction,'BitShiftNumber',num2str(abs(n)),'BinPtShiftNumber','0');
end

function p = bit_slice(s,name,src,msb,lsb,xy)
p = block(s,name,'hdlsllib/Logic and Bit Operations/Bit Slice',xy,src, ...
    'lidx',num2str(msb),'ridx',num2str(lsb));
end

function p = logic(s,name,op,src,xy)
p = block(s,name,'built-in/Logic',xy,src,'Operator',op,'Inputs',num2str(numel(src)));
end

function p = cmp(s,name,src,relation,value,xy)
p = block(s,name,'simulink/Logic and Bit Operations/Compare To Constant',xy,src, ...
    'relop',relation,'const',value);
end

function p = constant(s,name,value,xy)
p = block(s,name,'built-in/Constant',xy,[],'Value',value,'VectorParams1D','off');
end

function p = select(s,name,on,enable,off,xy)
p = block(s,name,'built-in/Switch',xy,[on enable off],'Criteria','u2 ~= 0');
end

function p = sum_block(s,name,src,signs,type,xy)
p = block(s,name,'built-in/Sum',xy,src,'Inputs',signs,'IconShape','rectangular', ...
    'AccumDataTypeStr',type,'OutDataTypeStr',type,'RndMeth','Floor','SaturateOnIntegerOverflow','off');
end

function p = state(s,name,initial,xy)
b = basic(s,name+"_register",'built-in/UnitDelay',[xy xy+[64 28]], ...
    'InitialCondition',initial,'SampleTime','-1');
h = get_param(b,'PortHandles');
p = h.Outport;
end

function set_state(s,p,next)
h = get_param(get_param(p,'Parent'),'PortHandles');
wire(s,next,h.Inport);
end

function p = delay(s,name,src,initial,xy)
p = state(s,name,initial,xy);
set_state(s,p,src);
end

function p = hold_sample(s,name,src,enable,initial,xy,offset)
% Preserve From identifiers when spacing metadata stages.
anchor = xy;
if nargin == 7, xy(1) = xy(1) + offset; end
p = state(s,name,initial,xy+[100 0]);
publish(s,name,p,xy+[95 57]);
feedback = receive(s,name,anchor+[-90 52]);
from_xy = xy+[-tag_width(name)-15 52];
set_param(get_param(feedback,'Parent'),'Position',[from_xy from_xy+[tag_width(name) 28]]);
set_state(s,p,select(s,name+"_hold",src,enable,feedback,xy));
set_param(s+"/"+name+"_hold",'ShowName','off');
end

function publish(s,tag,src,xy)
b = basic(s,string(tag)+"_goto",'built-in/Goto',[xy xy+[tag_width(tag) 28]], ...
    'GotoTag',char(tag),'TagVisibility','local','ShowName','off');
p = get_param(b,'PortHandles');
wire(s,src,p.Inport);
end

function p = receive(s,tag,xy)
name = string(tag)+"_from_"+xy(1)+"_"+xy(2);
b = basic(s,name,'built-in/From',[xy xy+[tag_width(tag) 28]], ...
    'GotoTag',char(tag),'IconDisplay','Tag','ShowName','off');
h = get_param(b,'PortHandles');
p = h.Outport;
end

function width = tag_width(tag)
width = 35 + 7*strlength(tag);
end

function area(s,title,pos)
add_block('built-in/Area',[s '/' char(title)],'Position',pos, ...
    'BackgroundColor','[0.901961, 0.901961, 1]', ...
    'ForegroundColor','[0.901961, 0.901961, 1]', ...
    'FontSize','14','FontWeight','bold');
end

function print_system(model,folder,stage)
pre = [model '/AN706_Sampling/AN706_Preprocess'];
systems = {model,pre};
names = {'top','preprocess'};
if strcmp(stage,'after')
    systems = [systems {[pre '/Scale_Channels/Frame_metadata'], ...
        [pre '/Three_Phase_Currents'],[pre '/DC_Bus_Measurements'],[pre '/Scale_Channels'],[pre '/Scale_Channels/CH1_Ia'], ...
        [pre '/Scale_Channels/CH1_Ia/Round_ties_even'],[pre '/Calibrate_Offsets'], ...
        [pre '/Calibrate_Offsets/Mean_of_1024_frames'],[pre '/Calibrate_Offsets/Calibration_commands'], ...
        [pre '/Calibrate_Offsets/Active_coefficients'],[pre '/FOC_Qualification']}];
    names = [names {'metadata','phase','bus','lanes','channel','rounding','calibration','calibration_mean', ...
        'calibration_commands','calibration_coefficients','qualification'}];
end
for k = 1:numel(systems)
    print(['-s' systems{k}],'-dpng','-r120',fullfile(folder,[stage '_' names{k} '.png']));
end
end
