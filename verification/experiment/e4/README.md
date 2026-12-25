# E4 双核控制与禁驱动工程

## 当前入口 · E4-2 app3

[当前 Studio 界面与回环](app3/ui/README.md) · [app3 交付报告](app3/README.md) · [首轮审查修改与两轮回环](app3/review1/README.md) · [app3 配套清单](app3/manifest.json) · [E4-2 无母线操作卡](E4_2_ZH.md) · [交付与复审索引](../../../coordination/tasks/e4_2_preparation.md)

[#108](https://github.com/kazecode666/AXU5EV/pull/108) 交付 `D:/Project/AXU5EV/.runtime/e4/d1/app3`，手动启动项 `MBDL4_E4_2_Manual`，App `0x45344103`，构建 `mbdl4-e4-2`。仅完成离线准备，现场 `NOT_RUN`。禁驱动包允许受限的人工单次 F_Reset，默认只启用 CH1–3 换算，CH5 未标定时保留原码。

[#107 已合并](https://github.com/kazecode666/AXU5EV/pull/107)。`d1/app2` 是历史基线和整套回退版本，手动启动项 `MBDL4_E4_Manual`，App `0x45344102`，构建 `mbdl4-e4-1-r1`。回退时应按 [app2 清单](review1/manifest.json)配齐双核应用、原启动项、同版 Studio 和[原操作卡](https://github.com/kazecode666/AXU5EV/blob/640c6ddaf3b2694df65ce81558fc8a320230f417/verification/experiment/e4/E4_2_ZH.md)。该包在禁驱动时不开放 F_Reset，配置要求启用 CH5，不能混用 app3 流程。

## 历史报告 · E4-1 双核控制与禁驱动工程

以下内容及复跑命令均对应 #107 当时的版本。[原报告快照](https://github.com/kazecode666/AXU5EV/blob/640c6ddaf3b2694df65ce81558fc8a320230f417/verification/experiment/e4/README.md) · [提交与任务](../../../coordination/tasks/e4_1_drive_control.md) · [首轮复审证据](review1/README.md)

交付对象是 **E4-2 无母线禁驱动包**。实板接入、JTAG、下载、引脚、功率和运动均为 `NOT_RUN`。没有生成带模拟阈值的可上板工程。正式功率包 `NOT_GENERATED`，需台架证据和独立评审。旧 [E2 双核](../../../coordination/reports/e2_dual_control.md)与 [E3 现场记录](https://github.com/kazecode666/AXU5EV/pull/106)继续作为分工和接口依据。

**首轮修订**　使用 `d1/app2`。六项修改、预充约定和复跑命令见[定向结果](review1/README.md)。PL、平台和参数沿用初版，两个 ELF、手动启动项和 Studio 成套更新。下表保留审查基线 `b67448a` 的历史证据，原 `app1` 仅供整套回退。

| 核对项 | 初版结果与复核入口 |
|---|---|
| 模型与参数 | [实机模型](../../../simulation/experiment/AXU5EV_Motor_Control_System.slx) 1.175、[生成清单](../../../generated/experiment/e4_01/generation.json)、[ERT 摘要](ert.json)、[参数拒绝日志](parameters.txt)。每日参数不变，12 个拒绝检查及 3 个离线头文件编译防护通过。 |
| 连续实验 | [23 项主机验证与四路输出表](control/README.md) · [关键帧](control/evidence.txt)。真实中断处理及生成 C 加主机寄存器激励。一次预充、一次吸合、对齐、READY、速度暂停、位置重入和运行中一次结束。 |
| 快速保护 | [XSim 验证](rtl/README.md) · [波形](rtl/wave.svg) · [边沿和电流码](rtl/e4_wave.csv)。同帧峰值、短时禁止、互补和死区以 RTL 为准。 |
| 双核和界面 | [7 项双核服务检查](dual.txt) · [Studio 截图、导出与复跑](studio/README.md) · [操作说明](../../../docs/MOTOR_CONTROL_STUDIO_ZH.md)。另查 E1 只读及 E2/E3 共用布局，两项通过。 |
| 构建 | [Vivado 与 Vitis 摘录](build.txt) · [本地工程相对路径及 SHA-256](manifest.json)。只记录本套产物，原厂工程和大文件留在本地。 |

**配套版本**　Vivado / Vitis 2026.1，器件 `xczu5ev-sfvc784-2-i`。交付根 `D:/Project/AXU5EV/.runtime/e4/d1`，手动启动项 `MBDL4_E4_Manual`。FSBL 沿用初版 dual 平台。R5F_0 和 A53_0 分别核对 8、4 个编译单元，ELF 入口 0x3c 与 0x10000000，装载段无重叠，启动时均停在入口且不自动编程 PL。成套清单的 SHA-256 为 `b321c786d502da5ebc5e6161c7e0d00ce5e3a7d70ddc2a1fc7b5790b4e459c46`。平台生成有厂商 BSP 旧头文件、PHY 支持函数未用等编译警告，保留在本地 `../app1.log`。

## 控制与复核重点

AXU5EVB-E、AN706、J16 V0.3、26 针整口、MBDL4、AQM30-B2 并联、ABI-51X 20 倍细分，1 µm/count。电流 10 kHz、速度 1 kHz、位置 100 Hz，死区 1 µs。PI、位置 P、五态对齐和手动 Start 沿用原配置，纯仿真工程未改。

- PL 按[接口增量](../../../integration/ps_pl/AX04B_INTERFACE.md)完成同帧采样、FOC、PWM、阶段许可和快速联锁。ERRI/ERRU 独立低有效。对有效三相取绝对峰值，达到阈值立即封锁。锁存电流首因和原采样号，后续失去 ARM 或 STOP 不覆盖。离线激励从生成核有效 P274 到 P276 最终禁止约 40 ns，从 P275 登记到禁止约 20 ns。外部采样、走线、驱动器关断与电流衰减未计入。
- [R5F](../../../firmware/r5/motor_control/ax04b/e4_control.h)保持逐帧保护。只在资格连续时由 7→3→1 回到 READY，保持 RELCON，无位置保持力。运动前须重新选模、确认、使能和人工启动。结束实验由一次 END 触发，R5F 在完成减速、卸流、PWM 禁止、驱动退出和衰减确认后退至 0，再关闭缓冲。STOP 或故障直接撤权。等待的是 PL 实际采用的目标、版本、阶段和最终 PWM_EN。触点和驱动板响应另需实测。
- 阶段 7 已排队或已采用而 PWM_EN 尚低时，END 立即经 STOP 通路取消启动。已输出时按最新采样复核退级条件，失效则立即禁止并保留原因 22。受控退出分别处理速度、位置和未完成对齐，详见[退出条件](control/README.md#停机条件)。实机模型 `Motor_Control_ISR/Qualified_Runtime/Host_New_Frame/Host_Core` 在撤权时取消旧目标、以实测位置重建轨迹状态。READY 漂移 70 µm 后重启，起点 0.070 mm、Iq 给定 0，未采用的移动目标回执为取消。没有发出回原点指令。
- [A53](../../../firmware/a53_ro/reader.inc)负责单连接 GEM3，沿用 E2 的抢占 STOP、双启动代号、序号和邮箱机制。E4 ABI `0x45340002`，请求 128 B、快照 1864 B、邮箱 2112 B。线协议 1 扩展 `e4_schema=2`。App `0x45344102`、PL `0x45345001`、`mbdl4-e4-1-r1`。两个 ELF 与 Studio 核对整套指纹，R5F 另读实际 PL 身份、限幅及阈值。错配拒绝握手或初始化。
- 新指令 18 为预充人工确认，复用两个数值槽传入电源和电容侧电压，单位 V。19 为触点人工确认，20 为结束实验，21 仅在操作者确认故障原因排除后请求一次 F_Reset，22 仅确认软件故障锁存。控制器 CLEAR、驱动板 F_Reset、PI_Reset、Init_Reset 互相独立。F_Reset 空闲高、受限低脉冲 5000 拍约 100 µs，STOP 可打断，外部脉宽待测。默认包禁止 F_Reset。具备许可时，指令 21 随附低故障码及本次连续低电平编号，必须与执行时一致。确认预充后保留独立电压与采样保护，旧读数和预充计时不再参与吸合判断，继电器仍须人工单独请求。
- 常规发布每 10 个控制帧一次，紧急回执另行发布。Studio 展示请求、采用、首因和退出进度，STATUS、Trace 不续期。ACK 或趋势图不能证明电平或触点响应。7 项双核测试调用真实两端 C 服务、主机模拟 MMIO。Studio 默认包测试走本机 TCP，其余界面序列使用隔离模拟状态。各层的独立帧号不能串接为一次实机记录。

## 三条参数路径

1. [日常入口](../../../simulation/MotorControl/init_params.m)只设给定上限。默认使用 [T06](../../../simulation/MotorControl/T06.md)冻结的禁驱动参数和 FOC、E4 生成 C。`trip_ready=false`、保护值及阈值码均为 0。启用共享缓冲与确认功率分开，控制器 CLEAR 和 ARM 均拒绝。Studio 不提供在线改保护值的入口。
2. `offline-only` 仅供主机和 RTL。MATLAB 通过独立六行文件、记录 `offline:e4-1` 调用 `motor_config`，与[主机入口](../../../scripts/e4_params.py)的模拟快照逐字段一致。候选 1.5 Apeak / 30 mm/s / 10 mm/s。0.5 与 1.2 A 合成 1.3 A，Q24 四舍五入为 21810381，门限向下取整 25165824，须严格大于前者。2 A 为定点输入上界。正速度间隔只用于构建校验，运行按 |v| ≥ v_trip 一次判定。离线头要求 `E4_HOST_TEST`，禁止 ARM 与 AArch64 目标。旧 1.5/100/30 测试值未进入发布包。
3. 正式入口为 `scripts/e4_hw.py` 的 `--power --bench <独立快照目录>`，只能输入 [read_motor_protection](../../../simulation/MotorControl/read_motor_protection.m) 对应的 `motor_config(folder,init_params(),protectionFile)` 结果。除 `bench-v1`、`reviewed:<编号>`、日常参数和范围校验外，还必须存在 `coordination/reports/e4_bench/<编号>.json`。字段 `record` 为完整编号，`reviewer` 为评审人，`approved` 为 true，`board` 为 T06 首行，`params_sha256` 为该快照原字节摘要，`evidence` 为评审目录内相对路径到文件 SHA-256 的非空映射。缺文件、混用头文件、只换标签或哈希不合均拒绝。审核材料应随评审提交并由人核实其真实性。

评审记录的 `policy` 必须单独给出全部整数。`zero_ma`、`sum_ma` 为退出峰值和三相和上限（mA），`zero_um_s` 为停稳速度（µm/s），`vdc_lo_mv`、`vdc_hi_mv`、`vdc_diff_mv` 为预充窗口和容差（mV）。`settle_n`、`exit_n`、`precharge_n`、`precharge_timeout`、`heartbeat_n` 均以 100 µs 帧计。离线测试的 44–50 V、1 V、0.5 s 窗口、10 s 预充超时、0.1 A、1 mm/s、连续 100 帧和 1 s 退出超时仅用于区分通过与拒绝。缺省包仅用诊断计时和三相和检查，退出低流低速及预充窗口未配置。参数、来源、记录号、策略、参考限幅及 FOC 进入 PL 摘要，整套指纹再包含 ERT。

## 后续定值需要的证据

| 待确认 | 取得方法及对放行的影响 |
|---|---|
| 相电流、极性与峰值 | 另行批准并隔离后用可溯源电流参考逐相核对正负比例、符号、三相和、零流漂移、噪声、温升、饱和与瞬态误差。对照电机、并联绕组和驱动器允许峰值、持续时间与热限制，留出纹波、测量误差和关断期间电流上升量。不得按 2 A 输入范围直接放行。 |
| 驱动与母线 | 核实独立硬件限流、故障输出和急停，分段记录电流到阈值、ERRI/ERRU、六路、PWM_EN、驱动关断到电流回落。查明仅辅助供电时约 11.9 V 的来源和反送电。核实 CH5 采样点，对照电源与电容侧独立仪表、压差、稳定时间、超时、实际触点和断电放电曲线。R90 47 Ω 跨触点，RELCON=0 不保证隔离。 |
| 对齐与测速 | 称量包括滑台和负载的运动总质量，测摩擦，用独立位移参考核对双向速度误差和 5 ms 差分窗。分初始角记录峰值、保持末位置、释放位移、dq 电流和切角瞬态。[五组理想工况](control/README.md#对齐与-30-mms-候选)仅以 1.9 kg 线圈估算。+45° 和 −90° 触发超速，+5°、+15° 在 DONE 后卸流超时。0.2 mm/s 分辨率及约 2.5 ms 窗中心滞后不能忽略。可另评审较低对齐电流或更慢升流，未改阈值或整定。 |
| 失联与行程 | 测满载通信下心跳间隔、抖动、丢包、双核处理、停止到禁止延迟、双向最大滑行和两端净空。按每端实际净空分别扣除位置误差、失联期间位移、测速与关断延迟位移、制动或滑行及安全余量。保留 ±110 mm 软件限位、±120 mm 软件停机和对齐行程检查，独立机械限位和急停另验。 |

旧 `host_ms` 2500 对应 25000 帧，20/30 mm/s 下单是检测静默就会经过 50/75 mm。E4 使用独立 `heartbeat_n`，从 ARM 至退出包含 READY 和 STOPPING。Studio 目标 80 ms，首轮修订的[持续慢回执记录](review1/scheduler.txt)独立列出。初版离线 41 个间隔中位 81.761 ms、最大 354.921 ms，含截图开销。R5F 离线候选 5000 帧约 500 ms，在相同速度下仍会经过 10/15 mm，已耗尽或超过 10 mm 软件边界差。建议先实测最坏心跳间隔和丢包预算作为超时下界，以两端扣减后可用距离除以最坏速度作为上界。若不能同时满足，需降低试验速度、缩小可用行程或改进独立联锁，不能靠延长超时或普通查询续期解决。

## 工程与复跑

在 `C:/Users/lww/.codex/worktrees/t11/AXU5EV` 本分支根目录运行，保持旧工程和现有输出不动。主目录仅提供冻结的 T06 输入、厂商 PS、旧 BSP/手动启动模板和独立的输出根。Vitis 以新 XSA 重建平台、FSBL 和两个应用。旧工程的固定 XSA、旧 `motor_params.h` 和 `MC_TRIP_READY=0` 断言仍限于 E1/E2/E3 的原校验。没有调用板卡工具。

### 只核对本套

~~~powershell
$base = 'D:/Project/AXU5EV'
$built = "$base/.runtime/e4/d1"
python scripts/e4_params.py verify "$built/package"
python scripts/check_a53_ro.py --e4 $built app2
Get-FileHash "$built/app2/manifest.json", 'verification/experiment/e4/review1/manifest.json'
~~~

实际工程以 `d1/package` 为准。Vivado 启动时使用 `d1/params` 的冻结 FOC 输入，与位置重入修正及 ERT 生成并行。旧临时目录的 ERT 和整套指纹不用于交付。[校验器](../../../scripts/e4_pair.py)从综合清单及观察器的 OOC Tcl 逐个比对全部 29 份 FOC 文件，验证实际输入与新包的参数值、PL 摘要一致，并检查观察器和实时端点两个综合脚本的 `MC_ID=8388608`、`MC_IQ=20132659`、`MC_HASH=1590645093`、`E4_CONTROL`、`E4_I_TRIP_Q24=0`。新构建直接使用 `package`。保留原工程目录和绝对路径，方便复查 IP 脚本及 Vitis 启动项。

### 复跑受影响的主机用例

~~~powershell
$frozen = 'D:/Project/AXU5EV/.runtime/t06_96/run3/formal'
$gcc = 'C:/ProgramData/MATLAB/SupportPackages/R2026b/3P.instrset/mingw_w64.instrset/bin/gcc.exe'
$env:PATH = "$(Split-Path $gcc);$env:PATH"
$profiles = '.runtime/e4/review_params'
python tests/test_e4_parameters.py --frozen $frozen --output $profiles
python tests/test_e4_control.py --params $profiles --cc $gcc --output .runtime/e4/review_control
python tests/test_e4_pair.py --profiles $profiles --cc $gcc --output .runtime/e4/review_pair
~~~

每次使用新目录。参数脚本同时产生 `formal`（禁驱动）和 `formal_test`（仅主机）两套，名称沿用原夹具。另用 GCC 预处理离线头，分别带 `__arm__`、`__aarch64__` 或不定义 `E4_HOST_TEST`，三者均须失败。RTL 和 Qt 复跑见各自页面，本次主机输入为 `.runtime/e4/ert175`，在其他工作树可先用上述脚本将 `$profiles` 设为此新目录。

控制算法变更须从实机 SLX 开始。此次由 MATLAB R2026b 通过 MCP 使用既有 [ERT 入口](../../../simulation/experiment/scripts/axu5ev_experiment_generate_control.m)，等价参数如下。仅在重新生成时使用新的输出目录并更新版本及校验清单。默认编译主机 MEX 成功，未重复历史全量数值验证。生成时保留原模型的 Init_Done 初值提示，ARM 截止时间仍须另测。

~~~matlab
addpath(fullfile(root,'simulation','experiment','scripts'))
axu5ev_experiment_generate_control(fullfile(root,'.runtime','e4','ert_review'), ...
    fullfile(root,'.runtime','e4','ert_review_sources'),struct('run_validation',false))
~~~

### 从冻结输入重新构建禁驱动包

~~~powershell
$base = 'D:/Project/AXU5EV'
$frozen = "$base/.runtime/t06_96/run3/formal"
$new = "$base/.runtime/e4/review1"
python scripts/e4_hw.py $new --base $base --frozen $frozen
if ($LASTEXITCODE) { throw 'Vivado failed' }
./verification/experiment/e4/firmware.ps1 -Base $base -Candidate $new -Run app2 -Vitis 'E:/AMDDesignTools/2026.1/Vitis/bin/vitis.bat'
~~~

`scripts/check_a53_ro.py` 先核对 XSA 内 BIT、HWH、实际引脚、布线和时序，再核查平台、FSBL、编译源、参数头、ELF 架构与加载区、双核分工、符号和启动项。首次通过时写本地清单，复核时只比对。新的运行有自己的清单，不能借用本轮二进制哈希。

## 回退

先按现场预案独立断能，保存记录并结束当前连接。恢复时整套使用历史硬件、平台、应用、启动项与对应能力的 Studio，复核原清单。禁止从不同版本拼配。以下目录和启动项已离线核对存在，本轮未重新运行旧工程。

| 版本 | 历史工作区 | 启动项 |
|---|---|---|
| E4 初版 `b67448a` | [原清单](manifest.json)对应 `D:/Project/AXU5EV/.runtime/e4/d1/app1`，须配同提交 Studio | `MBDL4_E4_Manual` |
| E3 整口 | `D:/Project/AXU5EV/.runtime/e3/full1/app2` | `MBDL4_E3_CONTROL_Manual` |
| E2 双核 | `D:/Project/AXU5EV-e2/.runtime/e2/pair3` | `MBDL4_E2_Manual` |
| E1 只读 | `D:/Project/AXU5EV/.runtime/a99/ro8` | `MBDL4_A53_RO_Manual` |

[历史 E3 清单](../e3/RESULTS.md) · [E2 交付与 E1 回退](../../../coordination/reports/e2_dual_control.md)。回退不授予现场操作或功率许可。

## 约束范围与工具消息

- 以 `timing_summary.rpt` 的设计总表为准。路由器末轮估计 WNS +1.436 ns，实施后的独立 STA 为 +1.437 ns。内部未约束端点为 0。6 个异步输入为 ADC BUSY、QEPA/B/Z、ERRI/ERRU，首级同步路径按既有 [XDC](../../../hardware/axu5ev/motor_control/constraints/an706_chain.xdc) 使用例外。CH 数据与读控制时序另有输入输出约束。
- 两条 TIMING-18 指向 `j16_ctrl_enable_o`、`j16_f_reset_n_o`，没有外部接收器相对时钟的输出延迟预算。未添加假定的延迟或隐藏告警。两条用户逻辑 LUTAR-1 分别在观察器故障释放和 PWM 复位释放，其余五条来自调试核。仍须核实异步禁止、复位恢复、毛刺、板外传播及驱动响应，尤其不能将逻辑低脉宽当作实测。
- AXI ADC 子任务开始时 `runme.log` 记录 `Common 17-354` 写入 `C` 失败，发生在执行该 IP 的 Tcl 前，原因未确认。该次综合结束为 0 个错误、0 个严重警告，DCP 已生成，后续 `link_design` 日志确认读入并链接。保留原始日志。DRC 另有 DSP 流水、调试核 LUT 项和无可布负载等警告，不能把时序通过解释为所有告警清零。
- 设计总表 WNS / WHS / WPWS 为 +1.437 / +0.010 / +4.000 ns，三个失败端点数和布线错误数均为 0。ADC 的 17 条输入及 4 条输出分别核对最大、最小延迟路径，最小余量为 +8.772 / +18.742 ns 与 +1.437 / +3.205 ns。总线偏斜四条报告路径最小余量 +9.384 ns。CDC-15 四条警告的目的端均在调试核。J15 的 25 路和 J16 的 16 路球位、LVCMOS33 均相符，布线后六路 PWM、PWM_EN、ENCON、RELCON 由 GND 驱动，CTRL_EN 和 F_Reset 分别来自 LUT3 和 LUT5。默认包中未用的功率逻辑会被优化掉，这份 STA 仅覆盖禁驱动工程。正式定值后需要对新的功率实现重新核对全部路径。
