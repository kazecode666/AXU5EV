# MBDL4_CONTROL · AQM30-B2 并联电机

软件候选。板卡、真实母线、实际 PWM、驱动器、R5 实时性、对齐和运动均为 NOT_RUN。正式版有实际输出能力。保持动力隔离直至现场验证完成。1.2 A 为 Iq 给定上限，不能据此判定额定电流、启动推力或驱动安全电流。

## 正式入口

在本分支仓库根目录工作。R5 源模型为 simulation/experiment/AXU5EV_Motor_Control_System.slx，保留历史工具目录以兼容代码生成。PL 电流环源模型为 simulation/MotorControl/Motor_PL.slx，边界 FOC/FOC_DUT。只改 simulation/MotorControl/init_params.m，旧 axu5ev_experiment_parameters.m 负责映射模型工作区。不要在模型工作区或生成文件中单独改数字。

本次输出根目录 D:/Project/AXU5EV/.runtime/MotorControl。Vivado 打开 Drive/MBDL4_CONTROL/hardware/project/ax02a_ps.xpr，Vitis 打开 Drive/MBDL4_CONTROL/vitis。内部兼容组件 ax04b_realtime、ax04b_platform，手动启动项 MBDL4_CONTROL_Manual。bundle 内有 BIT/LTX/XSA、应用和 FSBL、启动配置、报告、Studio 与 SHA256。请勿将旧工程的启动配置移入新工作区。

## 参数速查

电流单位 Apeak，未按有效值换算。所有运行限制离线编译。取值区间只表示软件检查，真实物理范围仍待核实。

|init_params.m 中 c 的字段|当前值和作用|依赖|
|---|---|---|
|rs / ld / lq / tau / kf / udc|1.45 Ω、两轴 11.8 mH、电周期 30 mm、21.496 N/A、48 V 名义值|电机与电流 PI 计算。改电机需复核 PL|
|pwm_hz / dead_us / ts_acr / ts_asr / ts_pos|10 kHz、1 μs、100 μs / 1 ms / 10 ms，当前时序固定|跨 PL 和 R5，不能单改脚本|
|id_limit / iq_limit|±0.5 / ±1.2 A。Id 不低于对齐值，Iq 不低于积分限制，不能超过当前上限。速度 PI 及最终给定共用 Iq|R5、PL AXI、Studio|
|kp_acr / ki_acr / kaw_acr|59 / 7250 / 0.01228813559，KiTs 0.725。Q40 分别为 64871186038784、797145930138（KiTs）、13510947968|PL。由 xi、L、R、周期计算，离线改变后由 FOC_Fixed_Config 重新检查范围和定点量化，须重建 HDL|
|mod_max / udc_min / udc_max|电压矢量上限 0.9 × CH5 / √3，实测母线须在 12–60 V。调制与母线边界固定|PL，48 V 不替代实测|
|kp_asr / ki_asr / kaw_asr / iq_int_limit|0.03 / 0.05 / 0.4，KiTs 0.00005，积分限幅 ±0.20 A 且不超过 Iq|R5 双精度|
|v_limit / acc_up / acc_dn|速度给定绝对值 ≤20 mm/s，升降各 ≤100 mm/s²|R5、Studio|
|kp_pos / x_dead / v_pos|5 / 0.02 mm / 20 mm/s，位置环速度不超过 v_limit|R5|
|v_traj / a_traj / j_traj / ready_n / ramp_s|≤位置环速度、≤200 mm/s²、≤1000 mm/s³、5 拍、0.2 s|R5 轨迹|
|x_soft / x_hard / nm_count|±110 mm 软限位、±120 mm 故障边界，硬限必须在软限外。1000 nm/count，软限换算为 110000 count|R5、Studio，编码器比例固定|
|id_align / rise_n / hold_n / fall_n / trim|0.5 A，10000 + 30000 + 2000 = 42000 拍，4.2 s。各段 1–65535 整数，微调固定 0 rad|R5 对齐和完成判据|
|i_gain / dc_gain / u_gain / phase_sign|CH1–3、CH4、CH5 名义增益分别为 Q24 的 58182、58182、51200，三相方向 +/+/+，每相仅 ±1|R5 核对与 Studio 配置，通道实际校准单独核对|
|zero_n / host_ms|1024 点零偏，心跳 2500 ms 固定|PL、R5|

## 离线修改和生成

例如将 c.iq_limit 改为 0.25、c.v_limit 改为 10，v_pos 和 v_traj 默认随动。降低 Iq 不改变对齐 Id。先保存自己的工作，关闭同名旧模型。下列命令使用新的目录，避免覆盖冻结包。MATLAB 在当前分支根目录运行。

~~~matlab
addpath(fullfile(pwd,'simulation','MotorControl'))
generate_motor('D:/Project/AXU5EV/.runtime/MotorControl_next')
~~~

生成器检查参数，保存两个正式模型的工作区快照，导出 r5 和 hdl。PowerShell 在同一分支根目录运行，构建脚本更新生成源码、版本和 Studio 参数文件，保留原 bundle。执行前确认这些自动生成文件没有手工修改。

~~~powershell
& ./simulation/MotorControl/build.ps1 D:/Project/AXU5EV/.runtime/MotorControl_next
~~~

上述命令执行完整离线构建。纯速度、位置、轨迹、对齐时长只影响 R5 与 Studio，PL 标识及 HDL 相同时可以复用已验证硬件。电流给定边界改变 PL 比较值，必须重建。总线阈值、时钟、量程和保护不能仅通过改显示数值调整。在线 PI、波形整定和带同步激励的频响测量留待以后，现有阶跃记录不能替代伯德图。

## 核对与启动

~~~powershell
& ./simulation/MotorControl/verify.ps1 D:/Project/AXU5EV/.runtime/MotorControl/bundle
& ./simulation/MotorControl/verify.ps1 D:/Project/AXU5EV/.runtime/MotorControl/bundle -Studio
~~~

新构建使用其 bundle/verify.ps1 自检，另存对应 manifest.json 用于独立核对。启动 Studio 不会自动下载。现场经授权手动加载同一包的 BIT 与 ELF 后，核对应用 0x4158520c、PL 0x41584204。R5 启动时核对 PL 参数标识和两个 Q24 上限。Studio 连接时比对固件指纹和 PL 标识，断开时仅显示本地构建值。控制参数页只读，不能证明实际增益、相序或电流已校准。

## 操作顺序

1. 先核对现场安全条件，包括独立急停、限流、行程余量、驱动故障、参考地及接口电平。CTRL_EN 共用 U2、U3，开启编码器反馈也会打开控制缓冲。RELCON 断开时预充支路仍可能带电。软件 STOP 不能代替物理隔离。
2. 在动力隔离且三相真实零流时核对 CH1–3 方向和独立零偏，按现场数据填写 CH5，CH4 可选。应用参数后检查活动版本、掩码 23 或 31、各路零偏与换算量，再执行 1024 点零偏校准。配置改变、取消或失败需重新校准。UI 增益是提交值，未从 PL 独立读回增益寄存器。CH5 与三相同帧有效且在 12–60 V 范围才能控制。CH4 仅观测。无真实母线时控制保持禁止。
3. 行程零点必须由现场独立核实。先在已知机械基准位置保持静止，开启 QEP 反馈。连续计数建立后，确认电机仍在该位置，点「确认行程零点」。软件无法判别当前位置是否真是机械基准。计数变化时须 STOP 后重新定位并建立反馈。没有基准或独立行程保护时禁止运动。
4. 首次只能选择对齐。确认选择，清故障，等状态正常后点「准备实机控制」。依次操作继电器、驱动使能、开始对齐。每步核对 PL 已采用的状态和现场触点，不能靠延时推断。返回 6 表示尚未完成。保持反馈连续，等约 4.2 s 后查看「对齐完成」。未完成时不能切到速度或位置模式。
5. 模式切换前确认机械安全，按「停驱动并保留反馈」。若暂停返回 6 或被拒且驱动仍处于准备状态，心跳继续，输出可能仍在。立即复查并重试或 STOP。不要等待超时。核对 PWM_EN、ENCON、RELCON 均为 0，CTRL_EN 保持，行程零点与对齐仍有效。选择速度或位置，确认给定，清故障并重新逐步准备、吸合、使能和启动。位置模式等待稳定后再发目标。失去驱动力后机械仍可能运动。
6. STOP 撤销驱动和共享缓冲，清除行程确认与对齐。重新启动必须重新核实行程零点并完成对齐。异常断线或连接被替换也走停机流程。普通 status 不延长运行，只有在当前 TCP 连接上准备成功的 Studio 才定时发送 drive-heartbeat。网络静默时 25000 帧约 2.5 s 后停机。按 20 mm/s 估算期间可行进 50 mm，另有惯性距离。这不是停车距离上限。首轮须具备独立急停、硬件限流、机械限位及充分余量。不要用另一个客户端接管。
7. 软件禁用 F_Reset。RTL 的 5000 拍低脉冲为 100 µs，未取得驱动器最短脉宽依据。STOP 中断脉冲，不自动重启。清故障、对齐复位和 PI 复位分开。

正式入口保留对齐、速度、位置，直接电流模式仅在独立研究编译中保留。正常运行 Id 给定保持 0。实时运行中只更新给定，观察三相、Id/Iq 及参考、限幅前后 Ud/Uq、CH5、速度和位置。电压是控制器计算量，Q20 监测有量化与范围限制。短记录停机后再下载。发生异常先查看驱动状态、ERRI/ERRU、限位和停止原因，排除故障后才清除。PI 复位不清故障、不重定机械零点。禁止用重试或复位代替现场急停。
