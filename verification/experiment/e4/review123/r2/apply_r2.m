function apply_r2(model)
% One-time migration from 1.185. Run via MATLAB MCP on the experiment source.
assert(strcmp(get_param(model,'ModelVersion'),'1.185') && strcmp(get_param(model,'Dirty'),'off'))
sf = sfroot().find('-isa','Stateflow.Chart','Name','Angle_Init','-and','-regexp','Path',['^' model '/']);
assert(isscalar(sf))
inner=fileparts(sf.Path);
align=fileparts(inner);
rt=fileparts(align);
motion=find_system(rt,'SearchDepth',1,'Name','Motion_Control');
motion=motion{1};
assert(get_param(model,'ModelWorkspace').getVariable('Tau_e_mm')==30)
for old=sf.find('-isa','Stateflow.Data','Scope','Parameter')'
    if ~strcmp(old.Name,'Ramp_Ticks'),delete(old);end
end
ws=get_param(model,'ModelWorkspace');
sig=Simulink.Signal;sig.DataType='double';sig.InitialValue='0';
assignin(ws,'iq_init_ref',sig);
fn=Stateflow.EMFunction(sf);
fn.Script=fileread(fullfile(fileparts(mfilename('fullpath')),'microstep.m'));
fn.Position=[165 860 390 60];
data=Stateflow.Data(sf);data.Name='probe';data.Scope='Local';data.DataType='double';
data.Props.Array.Size='[23 1]';data.Props.InitialValue='0';
data=Stateflow.Data(sf);data.Name='k0';data.Scope='Local';data.DataType='double';
data=Stateflow.Data(sf);data.Name='iq_init_ref';data.Scope='Output';data.Port=7;data.DataType='double';
for a=sf.find('-isa','Stateflow.State')'
    switch a.Name
        case {'IDLE','DONE'}
            a.LabelString=strrep(a.LabelString,'entry:',sprintf('entry:\niq_init_ref = 0;'));
        otherwise
            switch a.Name
                case 'RAMP_ID'
                    num=1; tag='ALPHA_START';
                case 'HOLD_ALIGN'
                    num=2; tag='AXIS_PROBES';
                case 'RAMP_DOWN_ID'
                    num=3; tag='VERIFY_PHASE';
            end
            a.LabelString=sprintf(['%s\nen,du:\nAngle_Init_EN = 1;\nInit_Done = 0;\nInit_State_Num = %d;\n' ...
                '[probe,id_init_ref,...\n iq_init_ref] = ...\n microstep(probe,k0,x_mm);\nk0 = k0+1;'],tag,num);
            if num==3
                a.LabelString=[a.LabelString newline 'theta_offset_mem = probe(18);' newline 'Theta_Offset_auto = theta_offset_mem;'];
            end
    end
end
for t=sf.find('-isa','Stateflow.Transition')'
    switch t.SSIdNumber
        case 8
            t.LabelString=strrep(t.LabelString,'Start_Armed = false;',sprintf('Start_Armed = false; k0 = 0;'));
        case {11,12,48}
            t.LabelString=strrep(t.LabelString,'~Alignment_Permit]','~Alignment_Permit || probe(19)~=0]');
        case 13
            t.LabelString=[t.LabelString newline '{theta_offset_mem=0; Theta_Offset_auto=0; x_align_mm_latch=0;}'];
        case 43
            t.LabelString=sprintf('[after(20000,tick)]\n{x_align_mm_latch=x_mm;}');
        case 47
            t.LabelString='[after(12000,tick) && probe(19)==0]';
    end
end
% Add one local signal, extending the affected blocks without moving peers.
for row={ {sf.Path,inner,61,675}, {inner,align,55,795}, {align,rt,55,1980} }
    u=row{1}; block=u{1}; parent=u{2}; pitch=u{3}; left=u{4};
    rect=get_param(block,'Position'); rect(4)=rect(4)+pitch;
    set_param(block,'Position',rect);
    ports=get_param(block,'PortHandles');
    pt=get_param(ports.Outport(7),'Position'); y=pt(2);
    if strcmp(parent,rt)
        new=add_block('built-in/Goto',[parent '/Route_iq_init_ref'],'GotoTag','iq_init_ref',...
            'TagVisibility','local','ShowName','off','Position',[left y-10 left+135 y+10]);
    else
        new=add_block('built-in/Outport',[parent '/iq_init_ref'],'Port','7','Position',[left y-7 left+30 y+7]);
    end
    dest=get_param(new,'PortHandles');
    add_line(parent,ports.Outport(7),dest.Inport(1),'autorouting','on');
end
old=find_system(motion,'SearchDepth',1,'Name','Alignment_Iq_Zero');
pos=get_param(old{1},'Position');
dest=get_param(old{1},'PortHandles');
dest=get_param(get_param(dest.Outport,'Line'),'DstPortHandle');
delete_line(get_param(dest,'Line')); delete_block(old{1});
src=add_block('built-in/Inport',[motion '/iq_init_ref'],'Port','18','Position',[pos(1) pos(2)+8 pos(1)+30 pos(2)+22]);
ph=get_param(src,'PortHandles');add_line(motion,ph.Outport,dest,'autorouting','on');
set_param(get_param(dest,'Parent'),'Name','MIL_Align_Iq_Select');
rect=get_param(motion,'Position');rect(4)=rect(4)+45;set_param(motion,'Position',rect);
ph=get_param(motion,'PortHandles');pt=get_param(ph.Inport(18),'Position');
src=add_block('built-in/From',[rt '/Read_iq_init_ref'],'GotoTag','iq_init_ref',...
    'ShowName','off','Position',[1560 pt(2)-10 1695 pt(2)+10]);
src=get_param(src,'PortHandles');add_line(rt,src.Outport,ph.Inport(18),'autorouting','on');
% Align the dedicated feeder row with each input, preserving local tags.
for h=ph.Inport
    ln=get_param(h,'Line'); from=get_param(ln,'SrcBlockHandle');
    if any(strcmp(get_param(from,'BlockType'),{'From','Inport'}))
        rect=get_param(from,'Position'); target=get_param(h,'Position');
        rect([2 4])=rect([2 4])+target(2)-mean(rect([2 4]));
        set_param(from,'Position',rect);
    end
end
% Keep the motion-loop override active throughout verification. Only the PL
% multiplexer is switched from fixed zero to the candidate encoder path.
c=sfroot().find('-isa','Stateflow.EMChart','Name','Reference_Commit','-and','-regexp','Path',['^' model '/']);
assert(isscalar(c) && contains(c.Script,'angle_init=runtime(7);'))
c.Script=strrep(c.Script,'angle_init=runtime(7);','angle_init=double(runtime(7)~=0 && runtime(5)~=3);');
end
