function ax03c_layout_an706(pre)
% Lay out each functional region independently. Rows list the direct paths.
panel(pre, {
    '三相零偏与活动系数', "Calibrate_Offsets"
    '五路换算及帧对齐', "Scale_Channels"
    '三相与母线测量', ["Three_Phase_Currents","DC_Bus_Measurements"]
    '同帧控制资格', "FOC_Qualification"},2);
s = [pre '/Scale_Channels'];
lanes = ["CH1_Ia","CH2_Ib","CH3_Ic","CH4_Idc","CH5_Vdc"];
panel(s,{
    '五路采样与系数拆分', ["Split_3","Split_6","Split_7","Split_8"]
    '三相电流', lanes(1:3)
    '母线电流与电压', lanes(4:5)
    '采样使能与帧对齐', ["Strobe_A_register","Strobe_B_register","Strobe_result_register","Frame_metadata"]
    '换算结果与资格合并', ["Rounded_Q24_CH1_to_CH5 Rounded_Q24_CH1_to_CH5_column","Quality_CH1_to_CH5 Quality_CH1_to_CH5_column"]},3);
fields = ["Sample_id","Sample_tick","Config_version"];
stages = ["A","B","result"];
groups = cell(3,2);
for k = 1:3
    key = fields+"_"+stages(k);
    titles = ["第一级锁存","第二级锁存","结果锁存"];
    groups(k,:) = {char(titles(k)),key+"_hold "+key+"_register"};
end
panel([s '/Frame_metadata'],groups,3);
for lane = lanes
    path = char(string(s)+"/"+lane);
    extra = strings(1,0);
    if lane=="CH5_Vdc", extra="Nonnegative_before_rounding Voltage_qualified"; end
    panel(path,{
        '原码及差值', ["Extend_raw_s33 Raw_Q16","Subtract_bias_s33","Zero_on_missing_raw"]
        '满幅检查', "Raw_qualified"
        'A 级锁存', ["Delta_A_s33_hold Delta_A_s33_register","Gain_A_s32_hold Gain_A_s32_register","Quality_A_hold Quality_A_register"]
        'B 级乘积与资格', ["Product_s64","Product_B_s64_hold Product_B_s64_register","Quality_B_hold Quality_B_register"]
        '就近偶数与结果锁存', ["Round_ties_even",extra,"Result_Q24_s64_hold Result_Q24_s64_register","Result_quality_hold Result_quality_register"]},3);
    panel([path '/Round_ties_even'],{
        '商与余数', ["Arithmetic_right_16","Low_16_bits","Quotient_parity Odd_quotient"]
        '半位与奇偶判断', ["Above_half","Exactly_half Odd_half_tie","Round_up Increment_s64"]
        '舍入结果', "Rounded_Q24"},2);
end
for phase = [true false]
    if phase
        path = [pre '/Three_Phase_Currents'];
        names = ["Ia","Ib","Ic"];
    else
        path = [pre '/DC_Bus_Measurements'];
        names = ["Idc","Vdc"];
    end
    groups = {'通道拆分',["Rounded_CH1_to_CH5","Quality_CH1_to_CH5"]};
    for n = names
        q = n+"_Q24";
        if phase, q = [q,n+"_s64"]; end
        groups(end+1,:) = {char(n+"   定点转换与范围检查"), ...
            [q,n+"_valid"]}; %#ok<AGROW>
    end
    if phase
        groups(end+1,:) = {'三相电流、诊断和与资格', ...
            ["Measured_CH123 Measured_CH123_column","I_sum_Q24_s64","Valid_CH123 Valid_CH123_column"]};
    end
    if phase
        % Stack the three phase paths beside the splitter and vector outputs.
        groups = groups([1 2 5 3 4],:);
        panel(path,groups,2);
    else
        panel(path,groups,3);
    end
end
panel([pre '/FOC_Qualification'],{
    '三相资格与电压上下限', "Valid_CH123"
    '同帧资格与电压选择', ["FOC_frame_valid","Qualified_Vdc"]},2);
s = [pre '/Calibrate_Offsets'];
panel(s,{
    '命令与采样窗口', "Calibration_commands"
    '有效帧累计', ["Reset_count","Mean_of_1024_frames"]
    '系数提交', "Active_coefficients"
    '校准状态', ["Busy_or_new_attempt","Cancel_apply_or_complete Keep_calibrating","Next_busy Cal_busy_register"]
    '版本与单拍响应', ["Attempt_version_hold Attempt_version_register","Done_pulse_register","Reject_pulse_register","Failed_pulse_register"]},3);
panel([s '/Calibration_commands'],{
    '配置拆分', ["Requested_gains","Requested_enables"]
    '增益及使能检查', "Config_ok_CH"+(1:5)
    '五路配置资格', ["Config_ok_all","Active_phase_gains","Start_permitted"]
    '命令优先级', ["Permit_withdrawn Abort_if_busy","Clear_abort_or_withdraw","Commands_allowed","No_config_apply","No_cal_start","Sample_window"]
    '手动应用与拒绝', ["Apply_requested","Apply_accepted","Config_invalid Apply_rejected","Stop_or_apply","Interrupt_running"]
    '启动与中止', ["Start_requested","Start_accepted","Start_denied Reject_start","Calibration_failed"]},3);
panel([s '/Mean_of_1024_frames'],{
    '原码与满幅检查', ["Raw_CH123_and_bus","In_range_CH"+(1:3)]
    '同帧累计资格', "Accumulate_sample"
    '计数与完成脉冲', ["Add_frame","Calibration_complete","Count_or_hold","Count_or_clear Frame_count_register"]
    '三相累加与零偏', ["Raw_CH123 Raw_CH123_column Raw_s32","Accumulate_CH123","Mean_bias_Q16","Sum_or_hold","Sum_or_restart Sum_CH123_register"]},2);
panel([s '/Active_coefficients'],{
    '三相零偏与母线保留', ["Calibrated_bias_existing","Calibrated_bias Calibrated_bias_column","Bias_cal_or_hold","Bias_apply_priority Bias_Q16_register"]
    '增益与手动版本', ["Gain_apply_or_hold Gain_Q24_register","Requested_versions Requested_versions_column","Attempt_version_CH123 Attempt_version_CH123_column"]
    '版本提交', ["Calibrated_version_existing","Calibrated_version Calibrated_version_column","Version_cal_or_hold","Version_apply_priority Version_register"]
    '通道使能', ["Enable_CH123","Calibrated_enable_existing","Calibrated_enable Calibrated_enable_column","Enable_cal_or_hold","Enable_apply_priority","All_disabled","Clear_enables Enable_register"]
    '校准期间三相屏蔽', ["Block_phases","Pass_phases","Keep_bus_enables","Phase_enable_mask Phase_enable_mask_column","Mask_phase_enables","Clear_output_enables"]},3);
end

function panel(s,groups,cols)
% Capture source ports before replacing the temporary construction wiring.
blocks = find_system(s,'SearchDepth',1,'FindAll','on','Type','block');
blocks(blocks==get_param(s,'Handle'))=[];
src=[]; dst=[]; from=[]; go=[];
for b=blocks(:)'
    p=get_param(b,'PortHandles');
    switch get_param(b,'BlockType')
        case 'From', from(end+1)=b; continue
        case 'Goto', go(end+1)=b; continue
    end
    for d=p.Inport(:)'
        a=get_param(get_param(d,'Line'),'SrcPortHandle');
        owner=get_param(a,'Parent');
        if strcmp(get_param(owner,'BlockType'),'From')
            tag=get_param(owner,'GotoTag');
            g=go_source(s,tag);
            a=get_param(g,'SrcPortHandle');
        end
        src(end+1)=a; dst(end+1)=d; %#ok<AGROW>
    end
end
for b=blocks(:)'
    l=get_param(b,'LineHandles');
    for h=l.Outport(:)', if h>0, delete_line(h); end, end
end
for b=[from go], delete_block(b); end
for h=find_system(s,'FindAll','on','SearchDepth',1,'Type','annotation')'
    delete(get_param(h,'Object'));
end
% The direct paths within a row remain physical wires.
direct=false(size(src));
for i=1:numel(src)
    a=get_param(src(i),'Parent'); b=get_param(dst(i),'Parent');
    direct(i)=strcmp(get_param(b,'BlockType'),'Terminator') || ...
        (sum(src==src(i))==1 && (strcmp(get_param(a,'BlockType'),'Inport') || strcmp(get_param(b,'BlockType'),'Outport')));
end
% Inline single-use predicates and constants next to their consumer.
inline=false(size(src));
for i=1:numel(src)
    name=get_param(get_param(src(i),'Parent'),'Name');
    inline(i)=~isempty(regexp(name,['^(Not_(negative|positive)_rail|Gain_allowed_CH|Disabled_CH|' ...
        'Gain_nonzero_CH|Vdc_at_(least_12V|most_60V)|.*_at_(least_min|most_max)|' ...
        'Zero_(Vdc|delta|count|CH123)|One$|Reached_1024)'],'once'));
end
pitch=60; span=1000;
bottom=ones(1,cols)*40;
for k=1:size(groups,1)
    c=mod(k-1,cols)+1;
    if endsWith(s,'/Three_Phase_Currents') && k>3, c=2; end
    x=30+(c-1)*span; top=bottom(c); y=top+45;
    for row=groups{k,2}
        chain=split(row);
        left=x+265;
        first=get_param(char(string(s)+"/"+chain(1)),'PortHandles');
        if any(ismember(dst(inline),first.Inport)), left=left+200; end
        prev=[];
        for j=1:numel(chain)
            path=char(string(s)+"/"+chain(j));
            p=get_param(path,'PortHandles');
            type=get_param(path,'BlockType');
            n=max([1 numel(p.Inport) numel(p.Outport)]);
            w=145; h=max(40,n*pitch);
            switch type
                case 'SubSystem', if strcmp(get_param(path,'Mask'),'off'), w=265; end
                case {'Mux','Demux'}, w=12; set_param(path,'ShowName','off');
                case {'Logic','Switch','Sum','Product','UnitDelay'}, w=85;
            end
            if j==1
                height=h;
            else
                link=find(ismember(src,prev.Outport)&ismember(dst,p.Inport));
                assert(isscalar(link) && sum(src==src(link))==1,path);
                direct(link)=true;
                left=left+55;
                if numel(p.Inport)>1, left=left+205; end
                height=max(height,h);
            end
            set_param(path,'Position',[left y left+w y+h]);
            if j>1
                % Align the chain at the actual connected port, including Mux centres.
                u=get_param(src(link),'Position'); v=get_param(dst(link),'Position');
                if numel(p.Inport)==1
                    set_param(path,'Position',[left u(2)-h/2 left+w u(2)+h/2]);
                else
                    prior=get_param(src(link),'Parent');
                    rect=get_param(prior,'Position');
                    set_param(prior,'Position',rect+[0 v(2)-u(2) 0 v(2)-u(2)]);
                end
            end
            left=left+w; prev=p;
        end
        y=y+height+45;
    end
    add_block('built-in/Area',[s '/' groups{k,1}],'Position',[x top x+span-25 y], ...
        'BackgroundColor','[0.901961, 0.901961, 1]','ForegroundColor','[0.901961, 0.901961, 1]', ...
        'FontSize','14','FontWeight','bold');
    bottom(c)=y+30;
end
for i=find(inline)
    a=get_param(src(i),'Parent'); v=get_param(dst(i),'Position');
    set_param(a,'Position',[v(1)-205 v(2)-20 v(1)-60 v(2)+20],'ShowName','off');
    direct(i)=true;
end
% Fan-out inputs and exported taps occupy a separate aligned strip.
idx=0;
for b=blocks(~ismember(blocks,[from go]))'
    p=get_param(b,'PortHandles');
    switch get_param(b,'BlockType')
        case 'Inport'
            if any(direct & src==p.Outport), continue, end
        case 'Outport'
            if any(direct & dst==p.Inport), continue, end
        otherwise, continue
    end
    x=245+mod(idx,2*cols)*500; y=max(bottom)+45+55*floor(idx/(2*cols));
    set_param(b,'Position',[x y-7 x+30 y+7]); idx=idx+1;
end
for i=find(direct)
    a=get_param(src(i),'Parent'); b=get_param(dst(i),'Parent');
    u=get_param(src(i),'Position'); v=get_param(dst(i),'Position');
    if strcmp(get_param(a,'BlockType'),'Inport')
        set_param(a,'Position',[v(1)-165 v(2)-7 v(1)-135 v(2)+7]);
    elseif strcmp(get_param(b,'BlockType'),'Outport')
        set_param(b,'Position',[u(1)+115 u(2)-7 u(1)+145 u(2)+7]);
    elseif strcmp(get_param(b,'BlockType'),'Terminator')
        set_param(b,'Position',[u(1)+55 u(2)-10 u(1)+75 u(2)+10],'ShowName','off');
    end
    add_line(s,src(i),dst(i),'autorouting','on');
end
for a=unique(src(~direct),'stable')
    tag=signal_tag(a);
    pos=get_param(a,'Position');
    w=max(100,35+8*length(tag));
    g=add_block('built-in/Goto',[s '/Send_' tag],'GotoTag',tag,'TagVisibility','local', ...
        'ShowName','off','Position',[pos+[35 -15] pos+[35+w 15]]);
    p=get_param(g,'PortHandles'); add_line(s,a,p.Inport);
    for i=find(src==a & ~direct)
        pos=get_param(dst(i),'Position');
        f=add_block('built-in/From',[s '/Read_' tag '_' num2str(i)],'GotoTag',tag, ...
            'IconDisplay','Tag','ShowName','off','Position',[pos+[-35-w -15] pos+[-35 15]]);
        p=get_param(f,'PortHandles'); add_line(s,p.Outport,dst(i));
    end
end
end

function line=go_source(s,tag)
g=find_system(s,'SearchDepth',1,'BlockType','Goto','GotoTag',tag);
l=get_param(g{1},'LineHandles');
line=l.Inport;
end

function tag=signal_tag(a)
b=get_param(a,'Parent');
tag=get_param(b,'Name');
k=get_param(a,'PortNumber');
switch get_param(b,'BlockType')
    case 'SubSystem'
        if strcmp(get_param(b,'Mask'),'on'), return, end
        out=find_system(b,'SearchDepth',1,'BlockType','Outport','Port',num2str(k));
        tag=get_param(out{1},'Name');
        if startsWith(get_param(b,'Name'),'CH')
            tag=[get_param(b,'Name') '_' tag];
        end
    case 'Demux'
        tag=regexprep(tag,'_CH1_to_CH5$','');
        tag=replace(tag,{'Split_3','Split_6','Split_7','Split_8'},{'Raw','Bias','Gain','Enable'});
        tag=[tag '_' num2str(k)];
    case 'UnitDelay'
        tag=erase(tag,'_register');
end
end
