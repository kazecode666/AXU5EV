# MotorControl · AQM30-B2 并联电机

## E4 当前入口与构建范围

[连续实验交付](../../coordination/tasks/e4_continuous_motion.md) · [模型与轨迹验证](../../verification/experiment/e4/review116/MODEL.md) · [白盒](../../docs/AXU5EV_EXPERIMENT_WHITEBOX_ZH.md) · [工作区](../../docs/WORKSPACE_GUIDE_ZH.md) · [无母线操作卡](../../verification/experiment/e4/E4_2_ZH.md)。实机 `NOT_RUN`。

实机模型入口为 [START_EXPERIMENT](../START_EXPERIMENT.m)。纯仿真独立，保留其 Host 和布局。日常 `init_params.m`、[e4.json](e4.json) 和 `motor_config(folder,init_params(),'e4')` 生成参数，E1–E3 保持原入口。用 [e4_params.py](../../scripts/e4_params.py) 核对冻结 T06 输入、FOC 和 E4 1.179 ERT。已有导出不需重跑会保存模型的生成器。

E4 的 CH5 工程名义增益由 `e4.json` 的 `u_gain` 就近取偶生成，保留 PL 身份核对。独立标定经[复核和应用](../../verification/experiment/e4/review111b/README.md)采用本轮正 G24、B16，重新读回，无需重建。只有更改工程参数才重新生成快照，重建 PL、平台、FSBL 与两份 ELF，复核 Studio、清单及独立双核版本。归档提交与固件来源可不同。

本版 d6/app17 复用 T06 FOC 源并重建 PL，R5F 使用 [e4_03 生成源](../../generated/experiment/e4_03/generation.json)。位置任务按每段 MOVE 接受拍锁存 V/A/J 与位置环限速，拒绝后沿用原约束。运行上限启动 20 mm/s，在线工程范围 1–30 mm/s，位置环和规划满足 `1 ≤ v_traj ≤ v_pos ≤ v_limit`。速度给定在斜坡前限幅，位置环输出按本次任务限幅，斜坡状态跟随经过行程约束的最终参考，独立超速保护值 100 mm/s 也覆盖初始对齐。三相负增益、PI、电流限制不变。

**上调前核实两端余量。** 软界 ±110 mm 至硬界 ±120 mm 每端 10 mm。按 100 mm/s² 参考斜坡，30 mm/s 的理想减速距离 4.5 mm，小于一半间距。生成 C 双向 ±30 → 0 各用 3000 拍、0.3000 s，参考积分 ±4.498500 mm。离线注入只验证参考变化。现场须复核跟踪、带载减速、失能滑行与完整退出耗时，留足提前减速距离。详见[核算与用例](../../verification/experiment/e4/review116/MODEL.md)。

[d5/app16](../../verification/experiment/e4/review115/pl/README.md) 保留原 BIT、XSA、双核和旧参数回退。以下在 t11 仓库根核对本版。复建选全新目录和应用名，事先提交配套固件与构建脚本。应用脚本先从同一 XSA 建平台、FSBL，再编译两核及校验一键和手动项。全程离线。

```powershell
$base = 'D:/Project/AXU5EV'
python scripts/check_a53_ro.py --e4 "$base/.runtime/e4/d6" app17

# 复建示例。输出目录须不存在
$d = "$base/.runtime/e4/next"
python scripts/e4_hw.py $d --base $base --vivado E:/AMDDesignTools/2026.1/Vivado/bin/vivado.bat --frozen "$base/.runtime/t06_96/run3/formal"
if ($LASTEXITCODE -ne 0) { throw 'E4 hardware failed' }
./verification/experiment/e4/firmware.ps1 -Base $base -Candidate $d -Run next1 -Vitis 'E:/AMDDesignTools/2026.1/Vitis/bin/vitis.bat'
```

`e4_hw.py` 为正常实机硬件构建入口。修改初值或策略先复核 MATLAB 与 Python 的参数一致性，再从新 `package/motor.json` 发布同版 `scripts/motor_control_studio/e4_motor.json`，配套检查会拒绝不一致。电流门限、PL 摘要、RTL、时基或端口变化重建 PL、平台和两核。仅 R5F / A53 逻辑、速度策略变更也需重验参数、配套、两核和 Studio，复用 PL 的前提是综合输入、摘要和接口全部一致。控制算法只改模型源，复核生成封存后更新相应层。只推进实验阶段无需换包。正式控制整定不变，[策略、现场缺项与证据格式](../../verification/experiment/e4/review13/control.md)。

## 历史 MBDL4_CONTROL 与共用参数

软件候选。板卡、真实母线、实际 PWM、驱动器、R5 实时性、对齐和运动均为 NOT_RUN。正式硬件包含实际驱动输出。保持动力隔离直至现场验证完成。1.2 A 为 Iq 给定上限，不能据此判定额定电流、启动推力或驱动安全电流。

**本包禁止功率启动。** 日常调参只设置给定上限，无需填写三项跳闸参数。当前构建未配置实测保护，Studio 禁用准备，R5 拒绝清除启动禁止和 ARM。只允许离线核对，下面的运行步骤供阈值确认、重新构建及现场独立验证完成后使用。

## 给定与实测保护

本机沿用 F28335 试验台的 AQM30-B2 并联电机和 ABI-51X。按实机 20 倍细分计，最终每计数 1 μm，每毫米 1000 计数，每个 30 mm 电周期 30000 计数。直流电源规格为 0～60 V、20 A。模型名义母线仍为 48 V，控制使用 CH5 实测值。

在 `init_params.m` 中调整 `id_limit`、`iq_limit` 和 `v_limit`。实测保护由单独评审的文件提供，日常参数中不填写。下表说明其内部含义。

|量|来源与处理|
|---|---|
|iq_limit、id_limit、v_limit|参考指令限制，不能检测实际过流或超速|
|i_trip|Apeak。PL 取同一采样帧 max(abs(ia),abs(ib),abs(ic))，Q24。任一相达到阈值即停。CH4 仅观测|
|v_trip|mm/s。R5 检查编码器速度绝对值，达到阈值即停。无效速度、非有限值或丢失测量禁止运行|
|v_margin|mm/s。须大于零，v_trip ≥ v_limit + v_margin。根据速度误差、采样和停止期间可能增速确定。独立验证最坏停止距离、惯性滑行和两端余量，速度差不能代替制动距离|

三项全部缺省时，motor_config.m 为旧版生成接口保留全零未配置状态。部分缺省时拒绝生成。只改给定上限不会解除启动禁止。相电流阈值向下量化后必须高于参考矢量上限 hypot(id_limit,iq_limit)，不超过定点输入包络 2 A。速度不超过电角速度设计包络 100 rad/s 按电周期换算的上限。两者均为算法适用范围，不代表设备允许值。若实测允许值不足，应降低给定或停止试验。原脚本 500 mm/s 不参与保护。

现场须确认电机、驱动、电源、传感器及独立限流允许的峰值和持续时间，核实相电流比例、极性、速度比例、急停及限位。仿真值不得进入实机包。软件按采样反馈停止，无法替代硬件快速过流保护或保证捕获采样间尖峰。

运行中触发后撤销输出并锁存。系统诊断停机原因 13 为相电流、14 为速度、15 为保护测量无效、16 为阈值未配置。PL 先行禁止或编码器失效也可能显示原有反馈故障。恢复数值不会重启。查明原因后明确执行 STOP 退回空闲状态，确认停止后在隔离状态重新开启反馈，核实校准和机械基准，明确清故障，重新对齐并手动启动。

### 反馈接口与离线回归

PL 0x41584205 的 AX04B_FB_FAULT 低 4 位仍为驱动故障。位 31 表示三相测量有效，位 30 至 4 为同一帧的无符号峰值 Q24，超过 27 位时饱和，不能回绕。R5 先分离高位，再按原有低位处理驱动故障。诊断快照不参与保护判断。

验证时先在干净的 MATLAB 工作区载入正式 R5 模型。对新目录 root，使用 generate_motor(fullfile(root,'formal'))、check_limits(fullfile(root,'reduced')) 和 check_feedback(root)。后者只为主机测试复制对应 ERT 并添加模拟保护值。正式与降额 FOC 系数相同，四套目录均使用相同的 hdl 子目录副本。check_feedback 自动复制 HDL、生成测试清单并导出各自的头文件与 motor.json。设置 MC_TEST_ROOT 为 root，运行 test_motor_control_ethernet.py 的 mbdl4_feedback、mbdl4_parameters 及 test_motor_control_studio.py 的 mbdl4_studio 用例。测试用的保护参数不得用于实机。

## 正式模型和历史单核入口

在本分支仓库根目录工作。R5 源模型为 simulation/experiment/AXU5EV_Motor_Control_System.slx，保留历史工具目录以兼容代码生成。PL 电流环源模型为 simulation/MotorControl/Motor_PL.slx，边界 FOC/FOC_DUT。只改 simulation/MotorControl/init_params.m，旧 axu5ev_experiment_parameters.m 负责映射模型工作区。不要在模型工作区或生成文件中单独改数字。

旧单核输出根目录 D:/Project/AXU5EV/.runtime/MotorProtection。Vivado 打开 Drive/MBDL4_CONTROL/hardware/project/ax02a_ps.xpr，Vitis 打开 Drive/MBDL4_CONTROL/vitis。内部兼容组件 ax04b_realtime、ax04b_platform，手动启动项 MBDL4_CONTROL_Manual。bundle 内有 BIT/LTX/XSA、应用和 FSBL、启动配置、报告、Studio 与 SHA256。请勿将旧工程的启动配置移入新工作区。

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
|i_gain / dc_gain / u_gain / phase_sign|CH1–3、CH4、CH5 名义增益分别为 Q24 的 58182、58182、51200，d5 和 d6 的三相方向 −/−/−，有效 G24 各 −58182。d4 为 +/+/+|R5 核对与 Studio 配置，通道实际校准单独核对|
|zero_n / host_ms|1024 点零偏，旧单核心跳 2500 ms。E4 改用独立 heartbeat_n|PL、R5|

## 可修改范围和 PI 单独修改

- 可以离线降额。上表的 0.5 / 1.2 A、20 mm/s、100 mm/s²、110 / 120 mm 等是当前软件上界。提高任一上界前须重新核查设备、数值范围、制动余量及保护回归。不要直接提高 motor_config.m 的校验上限。
- 固定项包括 PWM 和采样周期、母线 12–60 V、调制上限、qep_sign、编码器分辨率、电周期、对齐角和微调、零偏点数和心跳。派生项包括 KiTs、Q24/Q40、计数、对齐总拍数。旧兼容区不生效。
- 只改电流 Kp 时，先把 c.ki_acr 的联动公式替换为原值 7250，再把 c.kp_acr 的公式替换为已审核的新值，否则 Ki 会一起变化。只改 Ki 时仅替换 c.ki_acr 一行。保持 c.kaw_acr 不动。恢复公式后两者重新联动。检查 Kp、KiTs 和 Kaw 的 Q40 量化及 PL 时序。
- 速度环分别编辑 c.kp_asr 或 c.ki_asr，位置 P 编辑 c.kp_pos。增益须有限且为正，抗饱和系数在 (0,1]，现役电流定点校验还要求 Kaw ≤ 0.25。通过数值检查不保证闭环稳定。不要改生成 C、SV、头文件或 JSON。
- 生成时 generation.json 固定同轮参数、ERT 和 FOC HDL 文件摘要。构建前自动复核，源码或参数混用时重新生成整套文件，不手动重签清单。

## 台架保护文件

当前没有已核准的台架文件。无第二参数的 `generate_motor(folder)` 始终用于默认禁止输出包。获得独立现场依据和评审记录后，使用新目录和显式路径 `generate_motor(folder,protectionFile)`。不搜索默认文件，不沿用上次值。没有在线修改接口。参数或保护变更都要重建并核对整套指纹。

文件为 UTF-8 纯文本，严格六行，以下尖括号是占位符。第二行粘贴当前 MATLAB 的 `jsonencode(init_params())` 完整单行结果。日常值改变后须重新确认适用性并更新快照，无需在日常入口重填阈值。

~~~text
AXU5EV-MBDL4-AN706-AQM30B2-parallel-ABI51X-v1
<当前参数单行 JSON>
reviewed:<现场评审记录编号>
i_trip=<相电流峰值> Apeak
v_trip=<速度跳闸值> mm/s
v_margin=<速度余量> mm/s
~~~

编号以字母或数字开头，最多 64 个 ASCII 字母、数字、点、下划线或短横线。数值用正十进制，单位、空格和顺序须一致。文件缺失、残缺、台架或参数不符、超范围均停止生成。记录编号供追溯，指纹检查一致性，无法鉴定现场证据真伪。禁止将模拟记录改标为现场记录。

`offline:` 记录和直接向 motor_config 传入的三项模拟值只供主机测试。来源写入参数指纹。正式生成拒绝模拟记录，构建与打包按内容拒绝模拟来源及缺少来源的历史已配置包，即使改名也不放行。详见 [T06 离线结果](T06.md)。

## 离线修改和生成（后半为历史单核构建）

例如将 c.iq_limit 改为 0.25、c.v_limit 改为 10，v_pos 和 v_traj 默认随动。降低 Iq 不改变对齐 Id。先保存自己的工作，关闭同名旧模型。下列命令使用新的目录，避免覆盖冻结包。MATLAB 在当前分支根目录运行。

~~~matlab
addpath(fullfile(pwd,'simulation','MotorControl'))
generate_motor('D:/Project/AXU5EV/.runtime/MotorControl_next')
~~~

生成器检查参数，保存两个正式模型的工作区快照，导出 r5 和 hdl。PowerShell 在同一分支根目录运行，构建脚本更新生成源码、版本和 Studio 参数文件，保留原 bundle。执行前确认这些自动生成文件没有手工修改。

~~~powershell
& ./simulation/MotorControl/build.ps1 D:/Project/AXU5EV/.runtime/MotorControl_next
~~~

上述命令执行完整离线构建。纯速度、位置、轨迹、对齐时长只影响 R5 与 Studio，当前脚本统一执行全量构建，不提供单独复用 PL 的命令。电流给定边界改变 PL 比较值，必须重建。总线阈值、时钟、量程和保护不能仅通过改显示数值调整。在线 PI、波形整定和带同步激励的频响测量留待以后，现有阶跃记录不能替代伯德图。

## 旧单核核对与启动

~~~powershell
& ./simulation/MotorControl/verify.ps1 D:/Project/AXU5EV/.runtime/MotorProtection/bundle
& ./simulation/MotorControl/verify.ps1 D:/Project/AXU5EV/.runtime/MotorProtection/bundle -Studio
~~~

新构建使用其 bundle/verify.ps1 自检，另存对应 manifest.json 用于独立核对。启动 Studio 不会自动下载。现场经授权手动加载同一包的 BIT 与 ELF 后，核对应用 0x4158520d、PL 0x41584205。R5 启动时核对 PL 参数标识和两个 Q24 上限。Studio 连接时比对固件指纹和 PL 标识，断开时仅显示本地构建值。控制参数页只读，不能证明实际增益、相序或电流已校准。

## 旧单核操作顺序（仅历史记录）

1. 先核对现场安全条件，包括独立急停、限流、行程余量、驱动故障、参考地及接口电平。CTRL_EN 共用 U2、U3，开启编码器反馈也会打开控制缓冲。RELCON 断开时预充支路仍可能带电。软件 STOP 不能代替物理隔离。
2. 在动力隔离且三相真实零流时核对 CH1–3 方向和独立零偏，按现场数据填写 CH5，CH4 可选。应用参数后检查活动版本、掩码 23 或 31、各路零偏与换算量，再执行 1024 点零偏校准。配置改变、取消或失败需重新校准。UI 增益是提交值，未从 PL 独立读回增益寄存器。CH5 与三相同帧有效且在 12–60 V 范围才能控制。CH4 仅观测。无真实母线时控制保持禁止。
3. 行程零点必须由现场独立核实。先在已知机械基准位置保持静止，开启 QEP 反馈。连续计数建立后，确认电机仍在该位置，点「确认行程零点」。软件无法判别当前位置是否真是机械基准。计数变化时须 STOP 后重新定位并建立反馈。没有基准或独立行程保护时禁止运动。
4. 首次只能选择对齐。确认选择，清故障，等状态正常后点「准备实机控制」。依次操作继电器、驱动使能、开始对齐。每步核对 PL 已采用的状态和现场触点，不能靠延时推断。返回 6 表示尚未完成。保持反馈连续，等约 4.2 s 后查看「对齐完成」。未完成时不能切到速度或位置模式。
5. 模式切换前确认机械安全，按「停驱动并保留反馈」。若暂停返回 6 或被拒且驱动仍处于准备状态，心跳继续，输出可能仍在。立即复查并重试或 STOP。不要等待超时。核对 PWM_EN、ENCON、RELCON 均为 0，CTRL_EN 保持，行程零点与对齐仍有效。选择速度或位置，确认给定，清故障并重新逐步准备、吸合、使能和启动。位置模式等待稳定后再发目标。失去驱动力后机械仍可能运动。
6. STOP 撤销驱动和共享缓冲，清除行程确认与对齐。重新启动必须重新核实行程零点并完成对齐。异常断线或连接被替换也走停机流程。普通 status 不延长运行，只有在当前 TCP 连接上准备成功的 Studio 才定时发送 drive-heartbeat。网络静默时 25000 帧约 2.5 s 后停机。按 20 mm/s 估算期间可行进 50 mm，另有惯性距离。这不是停车距离上限。首轮须具备独立急停、硬件限流、机械限位及充分余量。不要用另一个客户端接管。
7. 旧单核软件禁用 F_Reset。RTL 的 5000 拍低脉冲为 100 µs，未取得驱动器最短脉宽依据。STOP 中断脉冲，不自动重启。清故障、对齐复位和 PI 复位分开。

正式入口保留对齐、速度、位置，直接电流模式仅在独立研究编译中保留。速度和位置模式 Id 默认 0 A，允许在 ±id_limit 内给定，非零值改变励磁及总电流，首次保持 0。实时运行中只更新给定，观察三相、Id/Iq 及参考、限幅前后 Ud/Uq、CH5、速度和位置。电压是控制器计算量，Q20 监测有量化与范围限制。短记录停机后再下载。发生异常先查看驱动状态、ERRI/ERRU、限位和停止原因，排除故障后才清除。PI 复位不清故障、不重定机械零点。禁止用重试或复位代替现场急停。
