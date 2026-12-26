# E4 统一工程 · d2 / app4 离线交付

[任务书第 12 与 11.2 节](https://github.com/kazecode666/AXU5EV/pull/108) · [参数审计与状态迁移表](control.md) · [接口](../../../../integration/ps_pl/AX04B_INTERFACE.md) · [配套清单](manifest.json) · [PL / STA 与 Vitis](implementation/README.md) · [Studio](#studio) · [无母线操作卡](../E4_2_ZH.md) · [CH5 空表](CH5_ZH.md)

**现场 NOT_RUN。** 本次未探测板卡、连接 JTAG、下载、上电、改线或运动。没有现场审核、标定或功率许可。E4-2 仍只安排另行确认后的无母线准备。不得因保护三项已有初值、离线流程走通或时序满足就申请实际输出。后续阶段由用户决定，同一套工程无需按实验阶段换包。

## 版本、入口与回退

- 基线 `906bb3093e7ca6e7d8711384feac740b0c28893b`。开发在 `C:/Users/lww/.codex/worktrees/t11/AXU5EV` 的 `codex/e4-2-preparation`。主目录 `D:/Project/AXU5EV` 原分支和三份未提交 SLX、实验记录均保留。保留 [纯仿真与实机独立入口](../../../../docs/WORKSPACE_GUIDE_ZH.md)，实机从 [START_EXPERIMENT](../../../../simulation/START_EXPERIMENT.m) 进入。
- 本机根目录 `D:/Project/AXU5EV/.runtime/e4`，用 `d2/hardware/ax04b_an706.{bit,xsa,ltx}`、`d2/platform/dual` 及 `d2/app4`。唯一手动项 `d2/app4/network/_ide/launch.json` 内 `MBDL4_E4_Unified_Manual`。控制 R5F_0，网络 A53_0。[重建范围与命令](../../../../simulation/MotorControl/README.md)。更换版本整套核验，手动项未执行。
- 桌面 `Motor Control Studio.lnk` 工作目录为上述 t11，解释器 `D:/Project/AXU5EV/.runtime/studio/venv/Scripts/python.exe`，参数 `-m scripts.motor_control_studio`。[快捷方式与实载模块](ui/desktop.txt)在原工作目录以相同解释器运行模块，隔离 QSettings，阻止外连，确认打开后断开且无工作线程。保留原快捷方式和个人设置。
- 升级时按清单核对整套文件，核对 Studio 本地快照和设备身份后才考虑下一步。旧 [app3 清单](../app3/manifest.json)及 [app2](../review1/manifest.json)保留在 d1。若要回退，整套选 d1 的 PL、平台、FSBL、app3 两核和原 `MBDL4_E4_2_Manual`，同一解释器和模块参数，**单独从** `app3-studio-906bb30` 目录启动。旧 Studio 来自基线的 git archive，旁存 `app3-studio-906bb30.zip`，SHA256 `d053b225f65e546a95da52701bac801e45402144411dc47d03d9f3ba5046feaa`。已核对旧模块导入和指纹 `1f79a86de68fe304924a74213ba2862a67b3c7ba6ebd0cf35e65452223ada0a9`。旧身份 mbdl4-e4-2 / App 45344103 / PL 45345001，禁止混搭。回退实机启动 NOT_RUN。

## 参数和生成检查

日常 [init_params](../../../../simulation/MotorControl/init_params.m) 与 [E4 唯一保护策略](../../../../simulation/MotorControl/e4.json) 生成 [MATLAB 导出](parameters/MATLAB.json)、[Python 配置](parameters/params.json)、[C 头](parameters/motor_params.h) 和 [Studio 快照](../../../../scripts/motor_control_studio/e4_motor.json)。MATLAB R2026b 只做参数导出，不打开、保存或关闭用户模型。MATLAB 与 Python 数值相等。冻结 T06 的 FOC 及配套 E4 ERT 1.175 逐件对[生成摘要](parameters/generation.json)，[AN706 输入](../../issue91/an706_candidate_sources.list)的预处理运算沿用现有生成模块，独立选择 CH5 的配置、版本、保留三相寄存器和过渡帧判据改在手写封装，未手改生成 C 或 SV，未重整定。

| 配套项 | 本次使用 |
|---|---|
| 应用 / PL / ABI / E4 schema | mbdl4-e4-unified-1 / 0x45344104 / PL 0x45345002 / ABI 0x45340003 / 3 |
| 参数指纹 | `a849e18d11a4a2ce345abb987a13147187c0461e9778af76e1bf4d5d9b29dcce` |
| PL 参数标识 | 2046389379。与接口身份分开 |
| 日常及保护导出 SHA256 | `8c3fbea1ad56aa0f89f610cc44739e8988ccd5dc7f3ba391295ee5e639d9dadb` |
| Studio e4_motor.json SHA256 | `d990ce185b0a13f68ddb44dc7eaf2cc29709b94dfa0b2aebcaa076f8a5bf2288`，与 d2 的 package/motor.json 逐字节相同 |
| 设计初值 | e4-design-v1，1.5 Apeak，30 mm/s，余量 10 mm/s。Q24 向下取整 25165824 > 21810381。30 = 20 + 10。余量只在生成和构建校验 |

[参数测试](parameters/check.txt)拒绝 11 个反例，含向上量化、合成上限等号、保护越界、余量不足、关闭保护、期限错误和混入旧头文件。`trip_ready` 仅代表保护配置。独立审核要求和待测项见[策略逐项复核](control.md)。

## 一对启动代号下的双核 C 连续记录

[双核测试](../../../../tests/test_e4_pair.py)在主机编译实际网络和控制源码，以夹具提供 MMIO、时钟、ADC、PL 采用与状态，直接驱动命令解析和共享邮箱。使用上表同一指纹，boot/net_boot = 1/1。以下只取同一次 `continuous`，共 127 笔请求及选取的应答字段，帧 3–57052 共 57,050 帧。每帧 sample_id 加 500、tick 加 5000。未分段换参。[请求与新采样](host/transactions.json) · [关键变化](host/changes.csv) · [逐帧原表 gzip](host/interrupts.csv.gz) · [含额外反例的日志](host/pair.txt)

| 帧 | 动作或已见回读 |
|---|---|
| 43 / 203 / 312 / 343 | 开 CTRL_EN，码 13。错号、错误码与重放拒绝，人工 21 一次，模拟 PL 确认后满双高，核灯 23 单独提交。核灯前禁止配置 |
| 353 / 363–1387 | 掩码 7、配置 24，三相 1024 点完成、校准 25。确认基准仍在 FEEDBACK。缺 CH5 时预充及后续命令拒绝 |
| 1503 / 1523 / 1543 | CH5 分次应用、撤销、应用，版本 26、27、28。掩码 23、7、23。全程无功率请求 |
| 1563 / 6582 / 6592 / 6603 | 明确准备才进入预充，等稳定，读回工作区电压，人工确认后才继续。之前输出和目标始终 0 |
| 6633 / 6643–6644 / 6663 / 6673–6674 | 确认模式，CLEAR 生效，正式 ARM。请求并采用 1，人工确认实际触点的指令独立。请求并采用 3，PWM_EN 低 |
| 6713 / 6714 / 6715–48714 / 48916 | 对齐请求 7、采用 7、最终 PWM_EN 有效分帧呈现。对齐 42000 帧，卸流退至 READY。READY 下更新 CH5 拒绝 |
| 49845 / 50883 / 51784 / 51785 / 51884 | 速度运行，PAUSE，先 PWM_EN 低，后 ENCON 撤，回 READY。没有重复吸合 |
| 53805 / 54843 / 55044 / 55045 / 55146 | 位置重入，直接一次 END，退 PWM、撤 ENCON、最后撤 RELCON 和 CTRL_EN，余下观察至 57052 |

最终逻辑 `4×PWM_EN + 2×ENCON + RELCON` 为 **0 → 1 → 3 → 7 → 3 → 1 → 3 → 7 → 3 → 1 → 3 → 7 → 3 → 1 → 0**。RELCON 仅在 6644–55145 连续为 1，所有帧首因为 0。目标、已发、采用、最终输出见原表。此处不表示实际引脚或触点。

| sample_id | 掩码 / 有效位 | CH5 活动 / 采样版本 | 原码 / 偏置 Q16 / 提交增益 Q24 | 回读 Udc |
|---|---|---|---|---|
| 701000 | 7 / 39 | 0 / 0 | 2048 / 0 / 0 | 未标定 |
| 756000 | 23 / 55 | 26 / 26 | 2048 / 134217728 / 51200 | 0 V |
| 766000 | 7 / 39 | 27 / 27 | 2048 / 0 / 0 | 未标定 |
| 776000 | 23 / 55 | 28 / 28 | 2048 / 134217728 / 51200 | 0 V |
| 3296000 | 23 / 55 | 28 / 28 | 17777 / 134217728 / 51200 | 48.0010986328125 V |

三相各自的活动 / 采样版本始终 25 / 25，偏置 Q16 为 708640768、708575232、708706304，三相有效、1024 点、和为 0。CH5 采用合成传递关系，原码、偏置和电压可相互复算。夹具不注入同帧 FOC 诊断快照，`foc_vdc_valid=false` 且 FOC 电压为空。此记录不用于评定真实换算精度。另测 15 ↔ 31、心跳归属、待发触点确认被 STOP 抢占、断线重连、A53 重启及 R5F 错配，不计入上述连续过程。

## 主机控制、SIL 与独立 RTL

[控制程序与 ERT 激励](../../../../tests/e4_control.c) · [运行日志](host/control.txt)。39 个正常配置定向场景，另有 2 个缩短退出期限的独立反例。单独缩短为 1000 帧只为证明校准采用独立 2048 帧期限，1025 帧完成可过、缺失到 2049 帧触发原因 20。这两例未混入主流程。

- 码 14/15、直接双高、自恢复、编号变化、复位拒绝或恢复失败、反馈丢失和复位中 STOP 分开检查。缺 CH5 时可校三相及记基准，不能发起预充。核对拒绝错误增益、版本、掩码、三相和、忙时重配。确认后故意延迟 100001 帧再请求 RELCON，原 48 V、现 46 V 不重套确认窗，51 V 独立越界导致 19。
- 测速 ±29.8 允许、±30 mm/s 即停，含未 ARM、RUN 和 READY。三相符号、等号与前一码另见 RTL。R5F 独立过流 sample_id 3184000，峰值和阈值均为 25165824，原因 13。检查行程、错序、退出反弹、失联 5000 帧、启动在途取消、READY 直接 END、正常 END 和 STOP。位置重入从实测 0.070 mm 开始，初始 Iq_ref 为 0。
- 五态对齐保留原整定。电机模型初始角差 0° 到 READY。**+5°、+15° 均在 58366 帧卸流超时**，原因 17，释放处模型测速仍达 5.2、15 mm/s。**+45°、−90° 在 7701、7420 帧超速**，原因 14，测速分别 −30、+30 mm/s。用例验证了保护响应，未取得这些初始角下的成功对齐，未改整定或门限。现场启动条件、机械约束、滑行净空和独立停机能力仍需复核。

[Xsim 完整 1024 点](rtl/full.txt) · [输出与复位边沿](rtl/full_wave.csv) · [槽内时刻](rtl/full_timing.csv) · [临界与取消](rtl/cancel.txt) · [边沿](rtl/cancel_wave.csv) · [时刻](rtl/cancel_timing.csv)

- Vivado Xsim 2026.1，使用相同 25165824、2046389379。完整轮 61,520,569 次检查，10 次启动，保持期继电器掉落 0。三路各正负三个边界，共 18 种，另验溢出、失效。独立提交 20 / 21 / 22，掩码 31 → 15 → 31，三相 19/19，偏置 0、点数 1024 未变。首脉冲 PWM 相位 100，检查六路互补和死区。F_Reset 低 5000 个名义 50 MHz 时钟，另一次被 STOP 打断。
- P0 共 1119，P300 IRQ、P334 JOIN、P351 冻结、P667 FOC 输出各 1118，P2500 采用和 P2504 返回各 27。自 P300 至最迟 P4984 名义 93.68 µs。边界轮只用首个真实槽及 1023 回放校准刺激，2,095,205 次检查。P4984 接受，P4985 拒绝并撤权，排队与已采用各取消两次，首脉冲 0。上述时刻为仿真，未测实体 IRQ、算法、网络或引脚延迟。

<a id="studio"></a>

## Studio 和第 11.2 节

实际 PySide6 窗口，离屏绘制、独立设置与实验目录。左上固定控制，右上 STOP，现场复核与读数按来源分开。[操作指南](../../../../docs/MOTOR_CONTROL_STUDIO_ZH.md) · [界面测试输出](ui/review.txt)

| 任务 | 复核 |
|---|---|
| P2-3 | [本次实验](ui/list.png)加入 adc_ch1_raw，选中、调序、收藏后取消、移除默认项，断开重连、重启、命名布局恢复和再次移除。旧布局迁移、别名去重，设备临时隐藏不支持项，不扩展编辑权限 |
| P3-1 | 同窗口逐个点击，E3 逻辑页 0/1/2/3，统一 E4 为 1/2/3/4，核对页名和侧栏，未发控制命令 |
| P3-2 | [初始离线高级诊断](ui/offline_diag.png)直接检查 legacy_adc_widgets，覆盖 AN706、断开有无快照、切旧设备。历史只按来源展示 |
| P3-3 | 控制与联锁按当前 R5F healthy 和匹配 settle_n 只读显示，检查 0、[99](ui/healthy99.png)、[100](ui/healthy.png) 及失效、过期、换配、STOP。不复用前轮满计数 |

- [设备概览](ui/system.png) · [实时](ui/start.png) · [990×570](ui/narrow.png) · [复位](ui/reset.png) · [核灯](ui/lamp.png) · [重开](ui/reopen.png) · [旧读数](ui/retained.png) · [校准](ui/cal.png) · [独立 CH5](ui/bus.png) · [STOP](ui/stop.png) · [归档](ui/records.png) · [回看](ui/waves.png)。
- [Qt 双核 C 回环 4 项](ui/feedback.txt)覆盖核灯前 STOP、同次供电重开、重复记录、单独再开趋势和 CH5。[双轮复核](ui/repeated.txt)和[CH5 复核](ui/ch5.txt)再次检查，独立更新和撤销均不重复记三相校准。Qt 测试采用单独模拟点，禁止挪作标定。
- [预充确认](ui/precharge.png) · [READY](ui/ready.png) · [运行](ui/run.png) · [暂停](ui/pause.png) · [结束](ui/ending.png)。[交互日志](ui/power.txt)从 PRECHARGE 注入模拟状态及测试替身，核实压差超限不能确认、双侧实测输入、触点确认、使能与 START 分开，暂停后位置重入、直接 END。此处为 Qt 交互测试，非双核连续记录。无实际审核文件。[慢链路调度](ui/scheduler.txt)独立注入约 90 ms 延时，PAUSE / END / STOP 入队至发送分别 91.1 / 91.1 / 92.6 ms，最大心跳间隔 184.1 ms。普通 Qt 模拟另见 power.txt，最大 347.247 ms。均不承诺硬件上限。
- [Studio 11 项](ui/studio.txt) · [记录 12 项](ui/recording.txt) · [停机核对 8 项](ui/stop.txt) · [离线原始记录](ui/offline.zip)。压缩包中 CH5、reopen 为双核夹具，power_mock 为状态替身。均含 experiment.json 和 trend.csv。主机夹具未编入实机 firmware_commit，原样保留未知，studio_revision 为测试当时版本及本地编辑状态。Trace 测试使用合成记录，PC 趋势和低速 Trace 均不验收硬件边沿。

## 复核过程和保留的失败

[原始失败日志及波形](failures/original.zip)按当次本地用例名保留。以下修正均未放宽正式保护。

| 初次记录 | 原因和复核 |
|---|---|
| uc1、uc6 | 第二次复位翻转不能固定期望为 1，新增打印引用字段错误。按实际翻转与首因字段修正，见 control.txt |
| q1、q2、q5、qr | 旧身份字段、原 app3 保护预期、折叠页点击方式及混合通道数据已过期。改用新身份和真实可见控件，见 studio、review、recording |
| q8、q10–12、q14 | 跨故障编号要停查，功率模拟补入本次资格，截图写盘移出确认时间段，第三点用正确合成原码 16156.32。见 feedback、ch5、power |
| q23 | 缩放时 status 过期会撤销一次确认。保留失败截图。复测捕获 status 过期而 sample 有效，确认无命令发出，等新状态后重新点选。窄窗 STOP 取消未提交请求，见 review |
| up10 | 增补工作电压样点时误以为有独立 FOC 快照。夹具只供 ADC 和 PS，核对 Udc 可复算且 FOC 电压为空。复跑逐帧输出 SHA256 不变，见 transactions 和 pair |
| urt4 | 迟交已自动撤 CTRL_EN，原测试再请求常规 STOP 导致错误等待。直接核对撤权和输出禁止，见 cancel |

## 离线复核方法

从 t11 根运行 `python verification/experiment/e4/unified/check_evidence.py`，只读核对已存参数、逐帧连续性、通道、RTL 相位、Qt 包和配套清单。复跑用新输出目录。下面为干净环境示例，已有 `.runtime/e4/unified/formal` 时应先核对复用，勿覆盖。Qt 依赖同一路径的 formal，使用桌面解释器，编译器 bin 放入进程 PATH。

```powershell
$gcc = 'C:/ProgramData/MATLAB/SupportPackages/R2026b/3P.instrset/mingw_w64.instrset/bin/gcc.exe'
$env:PATH = "$(Split-Path $gcc);$env:PATH"
$py = 'D:/Project/AXU5EV/.runtime/studio/venv/Scripts/python.exe'
$env:QT_QPA_PLATFORM = 'offscreen'
$env:QT_SCALE_FACTOR = '1'
$env:PYTHONUTF8 = '1'
$p = '.runtime/e4/unified'
if (!(Test-Path $p)) {
  python tests/test_e4_parameters.py --frozen D:/Project/AXU5EV/.runtime/t06_96/run3/formal --output $p
}
& $py tests/test_e4_control.py --cc $gcc --params $p --output .runtime/e4/replay_control
& $py tests/test_e4_pair.py --cc $gcc --profiles $p --output .runtime/e4/replay_pair
& $py tests/test_e42_ui.py -v Interface.test_controls Interface.test_review_list Interface.test_review_navigation Interface.test_review_diagnostic Interface.test_review_counter
& $py tests/test_e42_flow.py -v
& $py tests/test_e4_studio.py -v
& $py tests/test_e4_scheduler.py -v
& $py tests/test_e42_recording.py -v
& $py tests/test_e42_stop.py -v

$env:MC_AN706_PREPROCESS_LIST = (Resolve-Path verification/experiment/issue91/an706_candidate_sources.list).Path
$env:MC_FOC_DIR = (Resolve-Path "$p/formal/hdl/AXU5EV_Experiment_FOC").Path
$m = Get-Content "$p/formal/motor.json" -Raw | ConvertFrom-Json
$env:MC_ID = $m.values.id_q24
$env:MC_IQ = $m.values.iq_q24
$env:MC_HASH = $m.pl_hash
$env:E4_I_TRIP_Q24 = $m.values.trip_q24
./scripts/motor_control_run_rtl.ps1 -Suite an706-e4 -RunDir .runtime/e4/replay_full
./scripts/motor_control_run_rtl.ps1 -Suite an706-e4 -RunDir .runtime/e4/replay_cancel -E4ZeroReplay -E4Cancel
```

现场板卡、CH5 同窗配对、相电流与速度独立校核、供电连续性与灯态、真实预充、触点、六路波形、IRQ 延迟、停机滑行与运动均 **NOT_RUN**。无现场许可且不在本次范围，缺项和核实方法见[操作卡](../E4_2_ZH.md)及[策略表](control.md)。
