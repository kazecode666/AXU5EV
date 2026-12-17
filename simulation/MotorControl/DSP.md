# F28335 与 MBDL4_CONTROL 操作对照

对照 D:/Project/PMSLM_Simulation 下 PMSLM_Close_Loop_MBDL4_F28335_Backup.slx 的 FOC_3Close_Loop_Control、HWI_ADC_INT 和 PMSLM_Init_Params_MBDL4_F28335_Backup.m。该目录未找到独立 CCS .cproject，以下变量来自配套脚本和模型，未读取实板 CCS 内存。非 Backup 的 AUM3-S4 文件不提供本机电机参数。

|DSP 变量|AXU5EV 入口与执行位置|差异和处理|
|---|---|---|
|OffsetCal_EN、ADC_OffsetA/B、ADC_GainA/B、obs_Offset_Cal_Done|Studio 校准，PL AD7606 通道状态|原 2253、0.01664 不适用。三相独立采样，CH4 观测，CH5 参与控制|
|GPIO48_J4_EN_Manal、obs_QPOSCNT、obs_count_z、qep_mid_cnt|开启 QEP，PL 计数、Z 锁存，R5 确认行程零点|Z 观测与机械基准分开，禁止把自动对齐位置当作机械零点|
|obs_RELCON、ENCON_Manual、Close_Loop_EN|Studio 准备、继电器、使能、启动。R5 依次提交，PL 0x58 回读|不能通过手动写 GPIO 跳步。PWM 受母线、反馈、停止、故障约束|
|FReset_Manual、travel_fault_latch_z|诊断界面、清故障和 PL 异步禁止|F_Reset 禁用，保留低脉冲实现。ERRI、ERRU、行程及停止原因分开检查|
|PI_Reset_EN、Init_Reset、Init_Start、Align_EN、Angle_Init_EN|PI 复位、确认基准、对齐选择与手动开始|R5 五态对齐，Id_Init_Target 由 DSP 0.6 A 改用现役 0.5 A。失去连续反馈需重建基准|
|Init_State_Num、Init_Done、Theta_Offset_auto、Theta_Offset_Fine|控制状态、自动偏置、对齐完成|保留自动相位，微调锁零|
|Id_Ref_Set、Iq_Test_Mode、Iq_Test_Ref|速度和位置给定的 Id，内部速度环输出 Iq|正式版默认禁用直接电流模式，研究编译保留双向软限位。Ud_Test_EN、Uq_Test_EN、Uq_Zero_EN、sine_EN 不移植|
|v_ref_set、Pos_Loop_EN、x_ref_mm|速度或位置选择、确认、在线给定，R5 轨迹和速度 PI|停驱动保留反馈后换模式。速度斜率 DSP 50、现役 100 mm/s²，位置环上限 DSP 10、现役 20 mm/s|
|Kp_ACR、Ki_ACR、Kaw_d/q、Iq_Limit、Speed_loop_Iq_Limit|PL 电流环、R5 速度环、PS 与 PL 参考检查|DSP 4.3625、5925、0.2 不替换本机 PI。按用户确认恢复 Iq 1.2 A，积分仍限 0.2 A|
|Iq_fric_start/run、v_meas_zero_eps、V_meas_max|旧工作区兼容字段|现役 R5 未引用，0.4 / 0.05 A 不参与给定，500 mm/s 不构成超速保护。20 mm/s 限制给定|
|obs_ia/ib/ic、obs_id/iq、obs_id_ref/iq_ref、obs_etheta、obs_v_mmps、obs_x_mm|Studio 实时趋势、短记录、诊断|原始 ADC 和名义工程量分开。观察参考与反馈，记录停止原因|
|obs_ud/uq_raw、obs_ud/uq_lim、U_max、obs_sat_flag_z|PL 同帧监测，Studio 电压曲线|诊断字 80/81 为限幅前、75/76 为限幅后，带符号 Q20。比较前后差异，未复制 DSP 内部延迟标志和调试寄存器|
|停止与断线|停驱动并保留反馈、STOP、连接丢失、心跳超时|软件通信无法保证急停。驱动器实际过流阈值、硬件限流、行程开关和有效死区待现场核实|

参考上限与实测过流跳闸用途不同。没有已核实的相电流或 CH4 额定跳闸数值，实测保护路径已接入，正式阈值留零并禁止启动。保留 PL 输入有效性、故障引脚、母线及所有既有禁止条件。ADC 数值范围和定点饱和均不能充当独立硬件限流。
