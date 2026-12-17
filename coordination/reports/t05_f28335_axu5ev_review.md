# T05 · F28335 与 AXU5EV 首次功率前复核

2026-12-17 · kazecode666/AXU5EV [Draft #97](https://github.com/kazecode666/AXU5EV/pull/97) · 关联 #93 · **保持功率启动禁止，交 ChatGPT 复审。**

**59 / 4.3625 = 13.5244。** 两边均以 Apeak 误差产生 V 指令，比例支路没有隐藏的 Ts 或 ADC 码值倍率。AX 的 Kp=59 按 AQM30-B2 并联、L=11.8 mH、T=100 µs、ξ=1/√2 推导。F28335 的 Kp=4.3625 由用户在当时试验中自行选定。两者的数值差异本身不构成缺陷。只缩放 Kp 不能复现另一套控制器。半拍延迟的静止 RL 对比中，AX 首峰较低但触发电压限幅，三拍延迟下失稳。延迟与反馈符号仍需独立核实，未据此整定。

## 1 · 证据边界

- #95 基线 `1af8cba71d3ca1e29cad5479ba80867028dc86a0`，#97 输入 `c752e86202cfafcc1403cb397a8801a8de41a434` 仅增加任务报告。#96 `42f9efdf706d63e72618931acc56c479a51f331e` 单独 diff，未合入。
- D:/Project/AXU5EV 实际为 `codex/issue91-r1@010c54d0eb7ba9677c7a6d0e1cb1a174d9e46a97`。git status -uall 显示未暂存 simulation/experiment/pl/AXU5EV_Experiment_PL_HDL.slx、simulation/tests/encoder 下 AXU5EV_Encoder_Angle_HDL.slx 和 AXU5EV_Encoder_Components.slx，另有 实验记录/ 下 12 个未跟踪文件。当前 R5 模型与基线不同，MotorControl 目录缺失。未切分支或触碰这些文件。git archive 提取 #97 所需文件至 .runtime/t05_97/，下文 AX 路径均相对该快照或同 SHA 的 git show。使用独立索引交付。
- MATLAB MCP R2026b Update 1 初始 pwd 为 C:/Users/lww/Documents，无已加载图，base 仅 satkRoot。which -all 对 init_params、motor_config、Motor_PL、AXU5EV_Motor_Control_System、PMSLM_Init_Params_MBDL4_F28335_Backup 均无结果。绝对路径 load_system 后核对 FileName、ModelWorkspace、PortConnectivity、MaskValues、Commented 与 Stateflow XML，三图最终 Dirty 均 off。没有执行含 clear 的脚本、保存、关闭或运行生成入口。
- D = D:/Project/PMSLM_Simulation/PMSLM_Close_Loop_MBDL4_F28335_Backup.slx 下 FOC_3Close_Loop_Control。TI Delfino F2833x，模型工作区空。下列 DSP 数值来自同目录 PMSLM_Init_Params_MBDL4_F28335_Backup.m 文本和模块表达式，非在线 RAM。递归 15 个 C 文件中控制 C 位于 generated/f28388d_r2026a，非 Backup。非 Backup 的 PMSLM_Init_Params_MBDL4.m 标注 AUM3-S4、60 mm、flux=0.141，不能代替本次 AQM30-B2 并联的 30 mm、1.45 Ω、11.8 mH。F28335 二进制、浮点实际精度及最终编译优化未知。
- P = [Motor_PL](../../simulation/MotorControl/Motor_PL.slx)/FOC/FOC_DUT，R = [AXU5EV_Motor_Control_System](../../simulation/experiment/AXU5EV_Motor_Control_System.slx)/Motor_Control_ISR。两模型工作区读得 Kp_ACR=59、Ki_ACR=7250、Kaw_d/q≈0.0122881、Ts_ACR/ASR/POS=0.0001/0.001/0.01、Id/Iq 限制 0.5/1.2、Host_AutoStart_EN=0、每电周期 30000 count、ψ≈0.068424 Wb。P 的 FOC_Fixed_Config.Coefficients 另核 quantized。
- [生成入口](../../simulation/MotorControl/generate_motor.m) 将 cfg 写入两模型并保存，故只读现有输出。C 指 [R5 生成 C](../../generated/experiment/MotorControl/r5/AXU5EV_Motor_Control_System.c)，SV 指本地 .runtime/MotorProtection/hdl/AXU5EV_Experiment_FOC/AX04_FOC_*.sv。按 generation.json 重算 45 个源条目 SHA256，差异 0。C、motor_params.h、motor.json 与 PR 文本相同，[FOC 顶层](../../generated/experiment/MotorControl/FOC/AX04_FOC_FOC_DUT.sv) 与本地 Git blob 同为 dd6604267b8effae68c04eb12141a97c321edc7b。子模块留本地，不据此推断实板镜像。

## 2 · 电流环逐拍核算

D/FOC_Algorithm/{d,Iq} 和 P/{Id,Iq} 中 Sum 为参考减反馈，Add1 用旧 x，Add2 为 ++−，x_d_z、x_q_z 记忆积分电压。以下是正常闭环、测试注入关闭时的向量式。T=100 µs，e 单位 A，x、r、u、δ 单位 V，Kp 为 V/A，Ki 为 V/(A·s)，Kaw 无量纲。

|来源|限幅前 r[k]|x[k+1]|
|---|---|---|
|DSP|4.3625 e[k] + x[k]|x[k] + 0.5925 e[k] − 0.2 δ[k−1]|
|AX|59 e[k] + x[k] + (−ω Lq iq, ω (Ld id + ψ))|x[k] + 0.725 e[k] − 0.0122881356 δ[k−1]|

- 两边 dq_voltage_limiter 均取 s=min(1, 0.9 Vdc / (√3 (‖r‖₂ + 10⁻⁶)))，u=s r，δ=r−u。Subtract/1 后 Unit Delay/1 才回 Gain，回算量不再乘 T。0.999 用于标志比较。48 V 时半径 24.9415 V。DSP 常数 Udc，AX 用同帧 CH5。PI_Reset_EN 置零输出和下一积分，残差另有延迟，复位释放需留意旧值。DSP Uq_Zero_EN 另可复位 q，测试电压开关可绕过正常限幅。D 的 we 两输入接常零，Product1 注释，脚本 flux=0。AX 的 ω 来自 C:1993 速度换算和参考包，固定角路径另选。
- [init_params.m](../../simulation/MotorControl/init_params.m) 电流段给 ξ=1/√2，L/(4ξ²T)=59，Kp R/L=7250，min(0.2,TR/L)=0.0122881356。据[复审记录](https://github.com/kazecode666/AXU5EV/pull/97#pullrequestreview-6386153497)中的用户补充，DSP 的 Kp 为试验选值，脚本注释为保守带宽。其 Ki/Kp=1358.17 s⁻¹，AX 为 122.88 s⁻¹，后者匹配 R/L。Ki 比仅 1.224，Kaw 也不同。ADC 增益在误差之前，不能用两套 ADC 每码电流比解释 PI 比例。
- FOC_DUT.sv:55–73 相电流及给定 signed32 Q24、角 signed40 Q32、ω signed40 Q24、Vdc unsigned32 Q24，内部观测 signed64 Q40，duty unsigned32 Q30。Id.sv:141/159/192、Iq.sv:163/181/214 的十六进制乘数 3B0000000000、B99999999A、32550B480 各除 2⁴⁰ 得上表 Kp、KiT、Kaw。乘积扩位再舍入/饱和，Id:389 减耦合项，Iq 的 Sum1 加前馈。诊断电压字 80/81 与 75/76 为限前/后 Q20（[对照表](../../simulation/MotorControl/DSP.md)），不作内部 Q40 使用。DSP Sum 继承类型，无等价 Q 格式证据。

### 同一时基下的采样与采用

```text
名义 µs       0          6       6.68  7.02             50                 100
DSP          CTR=PRD → 顺序 ADC → HWI_ADC_INT → FOC 写影子 → CTR=ZERO 装载 → 下一 PRD
AX PL        P0 采样 → P300 IRQ → P334 → P351 冻结 → FOC → P2500 谷值采用 → 下一 P0
AX R5                   └────────── 外环/编码/COMMIT ≤ P4984 ──────────→ 下一参考
```

DSP 块名 ePWM4/5/6 的 useModule 实为 ePWM1/2/3。150 MHz 上下计数 TBPRD=7500，ePWM1 SOCA 首次 PRD，CMPA 零点装载，AHC 上下沿 150 tick。半拍成立以 ADC 和 ISR 赶上零点为前提，错过会多等周期。DSP 行中间事件无精确刻度。AX 依据 [AN706 顶层](../../hardware/axu5ev/motor_control/rtl/top/ax03c_an706_observer.sv) 的 IRQ_PHASE/JOIN_PHASE/FREEZE_PHASE、[控制器](../../hardware/axu5ev/motor_control/rtl/control/motor_foc_control.sv):116–125 和 [既有测试](../../verification/experiment/an706_t4/an706_chain_tb.sv):167/207/257。50 MHz 名义 5000 拍，P2504 回传，P2510 检查。P300 至 P4984 约 93.68 µs，R5 新给定到下一谷值约为本次 P0 后 150 µs。不能把这段加给同帧 PL 电流反馈。采用指比较值生效，首个开关沿随占空比及 1 µs 死区变化。采样孔径、实际端电压、ISR 最坏耗时与延迟均未实测。

### 离线复现

仓库根执行 `python coordination/reports/t05_rl.py`（本机 NumPy 2.5.4）。[脚本](t05_rl.py) 仅用静止单轴 L di/dt = u − Ri，零初值，另一轴为零，+1、−1、0 A 各 600 拍。按延迟整数部分排队，小数部分把一个 T 切成旧/新电压两段，各用指数精确积分。饱和仿真含上一拍回算。另对无饱和状态转移逐列求特征值，ρ 为最大模。

|延迟/T|DSP ρ / 首段峰值 A / 全程绝对峰值 A / 限幅拍|AX 同指标|
|---|---|---|
|0.5|0.97873 / 1.42677 / 1.85355 / 0|0.98771 / 1.01794 / 1.02047 / 16|
|1.5|0.98084 / 1.48165 / 1.96331 / 0|0.98771 / 1.18114 / 1.19875 / 19|
|2.5|0.98326 / 1.54606 / 2.09211 / 0|0.98771 / 1.37868 / 1.39583 / 23|
|3|0.98457 / 1.58237 / 2.16470 / 0|1.02296 / 1.49804 / 1.49804 / 772|

14 组均有有限输出。AX 第一拍原始 59 V 超限。三拍时 AX 线性局部不稳定，撤给定后末 10 ms 绝对峰值仍 0.5239 A，DSP 为 0.000363 A。ρ<1 仅说明对应固定延迟下小信号稳定。无机械运动、反电势、死区非线性、采样噪声、定点逐位运算或外围保护。超过输入包络的样本只显示数学趋势。三拍为压力假设，PL 缺帧会禁止输出，不能由此预测现场振荡。

## 3 · 反馈、对齐和运动链

|环节|DSP 备份的直接证据|AX 基线的直接证据及差异|
|---|---|---|
|采样|D/ADC//QEP 的 ADC 掩码为顺序 A1、B1，Current_Offset_Calibration 1024 点，初值 2253，完成前两路输出零，之后 (raw−auto)×0.01664 A，ic=−ia−ib|[参数头](../../generated/experiment/MotorControl/r5/motor_params.h) 与 [以太网校验](../../firmware/r5/motor_control/ethernet/motor_control_ethernet.c):517，AN706 CH1/2/3 对应 Ia/b/c，独立零偏、1024 点、符号 +++，名义 58182/2²⁴ A/码。CH4 同增益仅观测，CH5 为 51200/2²⁴ V/码，控制要求同帧有效、12–60 V。独立三路可检查和电流，物理顺序及斜率未证实|
|变换|D/FOC_Algorithm/Clack 的 Add、Add1、Gain2/3 给 α=(2a−b−c)/3、β=(b−c)/√3。Park Transform 和 Inverse Park Transform 均 D 轴、弧度|P/Clark、Park.sv:1608–1672 的 Offset=0，d=αcosθ+βsinθ，q=βcosθ−αsinθ。InversePark 对应 α=dcosθ−qsinθ、β=dsinθ+qcosθ。θ=0 时 d=α、q=β，交换 B/C 会反 β|
|SVPWM|两侧 SVPWMG 的 Sector、XYZ、T1T2、Duty Calculate 六路选择表一致。三个候选时间为 (T−T1−T2)、(T+T1−T2)、(T+T1+T2) 各除 4。DSP 选出 t 后 CMPA=t·150 MHz，上数清下数置|P 的 DutyGain=−20000，UpperDuty 偏置 1，故命令为 1−CMPA/7500，对应 DSP 理想 B 高占比，和 A 互补（本地 PMLSM_ePWM_Polarity_Check.md）。[PWM RTL](../../hardware/axu5ev/motor_control/rtl/pwm/pwm_three_phase.sv):2–3,36–64 按 C/5000 请求高侧并插死区。零向量双方均 50%，不足以判别反相，驱动端上下管对应仍待核实|
|位置|eQEP1 Quadrature、Clockwise，初始 2³¹，最大 2³²−1，D/ADC//QEP/Subtract2 后乘 0.001 mm。未见软件跨圈解包，跨边界不可直接作差|ABI-51X 20 倍细分后 1 µm/count，不再乘 4。motor_config.m:23 固定 +1，顶层 ENCODER_REVERSE 默认 0。C:510–566 在半量程边界按 ±2³² 修正到 int64，FFFFFFFF→0 为 +1。机械确认原点、Z 锁存、对齐偏置各自独立|
|速度和电角度|D/Caculate_measurement 用 50 拍位置差除 5 ms，再经 IIR Filter 低通参数 0.05、±500 截幅。对齐期间置零并复位滤波。角度 mod(2πx/30+自动偏置+微调,2π)|R/Feedback_Measurement，C:786–830 是 50 拍窗差×0.001×200 mm/s，量化步长 0.2 mm/s，窗中心滞后约 2.5 ms，无上述额外 IIR。未合格输出零仍须看 valid。C:1993 乘 2π/30 得 rad/s。顶层:493–518 用 P0 计数减机械零点，周期 30000，固定角 0 或编码器角加偏置，微调锁零|
|速度 PI|D/Triggered_Speed_loop 的 Add1 包含 friction_compensation（脚本起动/运行 0.40/0.05 A）。Reference_Manager 的速度斜率 50 mm/s²，测试 Iq 有独立旁路|R/Qualified_Runtime/Motion_Control，C:1622–1715，1 kHz，电流指令限 ±1.2 A，未限值为 0.03·速度误差+x，积分加 0.00005·误差再减 0.4·上一拍限幅差，限 ±0.20 A。两侧主 PI 相同。AX 斜率 100 mm/s²，无相同摩擦注入，旧字段不代表功能|
|位置与轨迹|D/Triggered_Position_loop 为 100 Hz，目标限 ±110 mm，P=5 s⁻¹，死区 0.02 mm，速度限 ±10 mm/s，直接给位置|C:1255–1315,1459–1495,1585，按距离 D 取速度、加速度、加加速度约束下的最小候选速度，20/200/1000（mm、s），最小加速段 0.2 s，匀速段 max(0,D/V−Ta)，Ready 5 拍。P 与死区保留，位置环速度限 ±20。±110 抑制向外运动，±120 软件硬边界见 C:737。对齐/电流模式另查双向模距离严格小于 110000 count，见 main:391|

### 对齐退出与复位

- D/Angle_Init 的 Stateflow 标签实际是 IDLE(0) → RAMP_ID(1) → HOLD_ALIGN(2) → DONE(3)。Init_Start 高且无复位、行程锁存时进入，10000 拍升至 0.6 A、保持 30000 拍，退出锁存 x₀ 和 mod(−2πx₀/30,2π)。脚本虽有 Id_Release_Ramp_Ticks=2000，图中无该状态。Reference_Manager/Switch3 直接切回 Id_Ref_Set（默认 0），因此有 0.6 A 给定阶跃。不能用同名参数认定五态等价。
- R/Qualified_Runtime/Alignment_Task/Enabled_Original_MIL/Angle_Init 与 C:940–1108 实现 0→1→2→3→4。手动 Start，升流每拍 0.00005 A 至 0.5 A，保持末锁存偏置，固定角下每拍降 0.00025 A，2000 拍后 DONE。下文 main 指 [ax04b_main.c](../../firmware/r5/motor_control/ax04b/ax04b_main.c)，其 961–985 核验采用的 DONE 版本与 42000 帧。若降流期间移动 Δx，切换角差为 2πΔx/30（模 2π），1 count 即 0.012°，不能保证零跳变。要同时审核末段位移、Id/Iq、限压、积分残值和版本。
- Init_Reset、许可撤销或故障可中断对齐，Start_Armed 要求重新释放。PI_Reset 只管调节器，速度 PI 在对齐、PWM 未请求、闭环关闭等条件下也复位（C:1630）。全局复位清 PL 状态与许可。CLEAR 只处理满足条件的禁止锁存，F_Reset 是驱动引脚。STOP 后机械可继续滑行。

## 4 · 驱动门控与失效路径

D/DRIVE_IO_Manager 的掩码、注释和接线（system_1435.xml）显示 GPIO48=手动值 OR 延迟行程故障，高断开共享输出，初值 1。GPIO60 RELCON 恒 1，48 拉低开放时即请求吸合。GPIO61 ENCON 手动高有效，默认 0。GPIO58 FReset_Manual 默认 0、脚本指示短暂置 1，GPIO59 固定 0。软件逻辑与接插件间反相未知。ePWM1–3 均 OSHT1/2 单次锁存、A/B 强制 Low。据用户提供的《MDBL4转接板》PWM 19/20 脚、《28335B PLUS》U20 及[迁移记录](ax03a_real_feedback_intake.md#L186)，F28335 设计接线为 PWM 19 脚 ERRI → XTZ2 → TZ2、PWM 20 脚 ERRU → XTZ1 → TZ1。实物有效极性和关断响应均未实测。[旧接口表](../../references/legacy/PMLSM_Hardware_Interface_Map.md)中的 GPIO67/68 仅适用于 F28388D。TZ 钳 PWM 不证明继电器断开。备份未见 AX 式暂停、心跳或重连握手，保留高电平 Start 有再入风险。

AX 核查 [顶层](../../hardware/axu5ev/motor_control/rtl/top/ax03c_an706_observer.sv):143–162,479–481,551–590、[AXI](../../hardware/axu5ev/motor_control/rtl/axi/ax04b_realtime_axi.sv):143–150,315,382–386、main:414–487,739–767,1569–1593,1708–1735 和 [Studio](../../scripts/motor_control_studio/window.py):478–498。下表为设计逻辑，C/R/E/P 分别是高有效 CTRL_EN、RELCON、ENCON、PWM_EN。ERRI_n/ERRU_n 正常 1，F_Reset_n 平时 1。表中驱动阶段在当前默认配置不可达。

|情形|C/R/E/P|反馈、禁止与恢复|
|---|---|---|
|上电或全局复位|0/0/0/0|无连续性资格，禁止自启|
|开启反馈、预充检查|1/0/0/0|共享缓冲也开放，需独立确认预充、零偏、QEP、机械零点。R=0 仍可能有预充电流|
|准备后继电器、使能、手动开始|1/1/0/0 → 1/1/1/0 → 1/1/1/1|stage 0→1→3→7，须先有安全包，错序、丢采用或 veto 撤销。回读不证明触点动作|
|PAUSE 成功|1/0/0/0|仅已对齐且有基准、状态 63、P300–4400。保留连续反馈与有效对齐，撤销准备及选择，需重新确认、清除、准备、分步启动。pending 或拒绝可能仍有输出|
|STOP|0/0/0/0|stop_pl 清基准、对齐及 QEP 资格，消耗旧 CLEAR/START 票据|
|任一错误脚低、失锁或无效帧|C 可能仍高，R/E/P=0|错误脚异步 veto，解除同步两拍，R5 撤权后 C=0。不得沿用失效反馈。实测越限走 R5 锁存停机，非异步通道|
|连接丢失或替换、静默超时|处理 STOP 后全 0|[通信说明](../../simulation/MotorControl/README.md) 与 main:509,745,1391，普通 status 不续命，25000 帧约 2.5 s，20 mm/s 可走 50 mm 另加滑行。PL 缺参考、非法提交、overrun 独立撤销，10000 逻辑拍看门狗约 200 µs，不负责检测 TCP 静默|
|恢复|先全 0，反馈另开|重新核实校准、连续计数、基准、故障原因，明确 CLEAR、ARM、对齐及手动启动。重连和故障脚回高均不能自启|

PL 保留停机禁止态下 5000 拍低脉冲（约 100 µs），但 MBDL4 的 DRIVER_RESET 在 main:1724 附近被拒绝。实际所需脉宽未知，不可用 DSP 软件位推断 PL 引脚。

## 5 · #96 独立影响与保护判定

[六文件差异](https://github.com/kazecode666/AXU5EV/compare/1af8cba71d3ca1e29cad5479ba80867028dc86a0...42f9efdf706d63e72618931acc56c479a51f331e) 限于 init_params.m、motor_config.m、check_feedback.m、README.md、Studio parameters.py 及 test_motor_control_studio.py。静态追踪如下。

1. #95 三项 i_trip/v_trip/v_margin 显式 0。#96 从常规入口去掉三项并补充编码器注释，motor_config 检查字段全有或全无，缺全补零，缺部分拒绝。完整传入仍受既有检查。check_feedback 的模拟值仅为隔离测试，增加缺字段和正式零值断言。本轮没有运行该入口。
2. [motor_config.m](../../simulation/MotorControl/motor_config.m):29–53 取三者任一非零为 ready 候选，再要求 floor(i_trip·2²⁴) 严格大于 round(hypot(1.2,0.5)·2²⁴)，即超过 1.3 A 对应码，并受 2 A 模型包络约束。速度余量正、跳闸高于给定且覆盖余量，受电角速度包络约束。这些是构建一致性条件，未给出设备额定值。
3. [params.py](../../simulation/MotorControl/params.py):17–44 封装 params.json、ERT 与 HDL 的摘要到头文件和 motor.json。#95 实读 MC_TRIP_READY=0、MC_TRIP_Q24=0、MC_V_TRIP=0，Studio trip_ready=false，PL_HASH=663686924。main:2609 校验 PL 身份及 Id/Iq 给定码，ethernet/motor_control_ethernet.c:668 发布指纹，[Studio parameters.py](../../scripts/motor_control_studio/parameters.py):11–20 核对。#96 改显示为构建保护值或未配置警告，未更新生成件、R5、RTL 或 window.py。
4. 顶层:447–462 将同帧三相最大绝对值放入 [30:4]，bit31 有效。main:376–386,856–865,890–902,1352–1366,2237 未配置返回 UNSET(16)，feedback_safe 为假，不能确认 CLEAR 或 ARM。若正式配置，测量无效、峰值码 ≥ 阈值或 |速度| ≥ 跳闸值都会阻止运行，armed 时撤权锁存。Studio 还要求 ready、trip_ready、未 armed、stage=32、基准/对齐资格及选择与清除确认。**#96 默认仍禁止启动**，仅为静态结论，未构建 #96。

给定限幅只限制请求。反相、失步、外力拖动、残余积分及采样间尖峰仍能造成过流或超速。实测停机依赖传感器、速度窗与调度，硬件钳位另需独立验证。可把日常调参简化为 Id/Iq、速度和行程范围，把保护依据、单位、适用硬件和版本保留在单独受审构建配置，缺失时保持禁止。禁止将测试阈值回填或仅改 UI 放行。

## 6 · 复审清单

|分类|结论与验收条件|
|---|---|
|必须修正|任何将 Backup 当成五态、直接沿用 AUM3 或把 1.2 A / 20 mm/s 当实测保护的验收口径。若要申请功率，必须先解决正式保护未配置，取得依据、单独评审并重建匹配产物。当前禁止符合预期|
|建议优化|隔离调参与保护配置。补充跨层时间戳、降流窗口位移与首拍角差、母线变化下限幅恢复的离线回放。复审 2.5 s 通信窗口与行程余量|
|保持原样|PI、位置 P、周期、手动 Start、五态、独立复位、暂停与 STOP 区别、阈值缺失禁止。保留原模型、现场记录和冻结包|
|首次功率前未决|相序/符号、零偏斜率、QEP 正向与零点、上下桥映射、预充和实际触点、ERRI/ERRU 至物理封锁、独立急停/行程/限流、驱动复位极性脉宽、死区、IRQ 到采用最坏延迟及失电滑行。0–60 V / 20 A 是电源规格，48 V 仅作名义计算。均需另行授权的独立证据|

本次已执行 Git 差异、MATLAB MCP 只读模型核对、生成源一致性检查与独立 Python 离线计算。Simulink 动态仿真、SIL、重生成、RTL 仿真、综合布线、ARM、ADC/QEP/PWM_TEST 专项、JTAG、下载、功率和运动均为 **NOT_RUN**。请复审半拍假设的证据边界、互补极性与对齐退出验收条件，以及 #96 的缺省禁止语义。
