# PR #108 第 13 节 · d3 / app5 离线复审

[配套清单](manifest.json) · [实现复核](implementation/README.md) · [控制与恢复](control.md) · [CH5](CH5_ZH.md) · [无母线操作卡](../E4_2_ZH.md) · [失败与限制](failures/README.md) · [原交付](../unified/README.md)

**当前为 Draft，现场与台架审核均为 NOT_RUN。** 继续使用统一工程和手动启动项。以下分别标注 RTL、主机 C、Qt 和工具构建的证据。没有板卡通信、下载、上电或物理测量。无母线准备仍须另获授权，后续功率阶段另行决定。

## 交付身份与回退

| 对象 | 本次核对值 |
|---|---|
| 审查基线 | `4b824f19de39109561d5531f454db3e3c8f286e7` |
| 参数与 PL 构建输入 | `7a2d7ac6333146ed6adf03653feaa643ddb07e6d`，接口 `0x45345003`，PL 摘要 `803490539` |
| R5F、A53、Studio | `b4d17da11791fe952e33f39401316df386b42719`，应用 `0x45344105`，E4 schema 4、ABI `0x45340004`，`mbdl4-e4-unified-2` |
| [参数快照](../../../../scripts/motor_control_studio/e4_motor.json) | `ddd786ce171a753161b5d51ccb0e9cdba322f7b889eef52635c44da94a581ede`，i_trip 1.5 Apeak / 25165824，v_trip 30 mm/s，v_margin 10 mm/s，CH5 51200 |
| PC 入口 | [桌面快捷方式](ui/shortcut.txt)从 t11 启动 `python -m scripts.motor_control_studio`。保留个人设置，离线检查使用隔离设置。[双核显示](ui/system.png) |
| 硬件及应用 | `D:/Project/AXU5EV/.runtime/e4/d3` 的 hardware、platform/dual、app5、package 与 e4_motor.json。唯一手动项 `app5/network/_ide/launch.json` 中的 `MBDL4_E4_Unified_Manual`，仅检查，未启动。 |

后续归档提交包含定向测试补充和文档。核对双核实际编译来源时用表内固件提交，勿用归档 HEAD 代替。先按[离线构建与配套检查](../../../../simulation/MotorControl/README.md)核对同一目录的 BIT/XSA/LTX、平台、FSBL、两份 ELF、启动项和快照。新旧包增益虽相同，接口、指纹和共享结构已变。禁止混用。

回退需整套选 `D:/Project/AXU5EV/.runtime/e4/d2` 的硬件、平台、FSBL、app4 的 control / network、同名手动项以及对应旧 Studio。[原清单](../unified/manifest.json) · [旧版配套验证](implementation/app4.txt) · [26 项清单和 65 个 Studio 文件](implementation/rollback.txt)。旧程序从同级 `app4-studio-4b824f1` 目录用同一桌面解释器及模块参数单独启动。压缩包 `app4-studio-4b824f1.zip` 的 SHA256 为 `07b8045d6bc54d2189969a76a95deb067f547cb617522376914ac9e3e4802be0`。旧身份 `mbdl4-e4-unified-1`，App `45344104`、PL `45345002`。原检查器须配合原提交的源码和快照。未操作实机回退。

## 八项逐条复核

### P2-1 同次供电正常退出

原版 STOP 路径能存恢复依据，END 回到 0 则丢失。现只在本连接 END 受理后保留恢复历史。状态 10 继续心跳和按序退出。撤销旧确认，等两份新回读，再由 R5F 重开和人工核实供电、灯态。[恢复条件](control.md) · [Qt 源码](../../../../tests/test_e4_studio.py) · [原始日志](ui/exit.txt) · [请求和两份回读](ui/reopen.json)

| Qt 模拟入口 | END 回执号 | 新 status / sample 请求号 | END / STOP | 两轮 F_Reset | 两轮应用 |
|---|---:|---:|---:|---:|---:|
| PRECHARGE 3 | 47 | 51 / 50 | 1 / 0 | 1 / 0 | 2 |
| READY 8 | 49 | 55 / 54 | 1 / 0 | 1 / 0 | 2 |
| RUN 9 直接 END | 45 | 49 / 48 | 1 / 0 | 1 / 0 | 2 |

这三例在模拟通信边界设定入口状态，boot/net_boot 均为 101/202。两轮开启 CTRL_EN、核灯、配置以及中间 END 用真实 Qt 控件。第二轮 99 帧仍禁，100 帧重新核灯。另有[速度、暂停、位置、END 长流程](ui/normal-end/experiment.json)、[退级画面](ui/ending.png)和[趋势](ui/normal-end/trend.csv)。[停机核对 9 例](ui/stop.txt)含 7/3/1 退级、缺读、拒绝、断连、换代号和矛盾。[慢通信](ui/scheduler.txt)覆盖心跳、END 和 STOP 抢占。仅反馈 [Qt + 主机 C 四例](ui/loopback.txt)和[同提交双轮](ui/loopback-build.txt)仍使用 STOP，复位 1/0，见[第一轮](ui/two1/experiment.json)和[第二轮](ui/two2/experiment.json)。[启动与直接双高拒绝](ui/studio.txt)。

### P2-2 三相校准恢复

旧 PL [清配置后仍报拒绝](failures/rtl.txt)，旧 IRQ 也可能携带旧错误。现用全配事务标志区分冻结帧，空闲禁止条件下清旧结果，仍检查新拒绝、忙、失败、版本、掩码和期限。[Xsim](rtl/cancel.txt) 对 START 阻挡、清理、超时、旧 IRQ 和真实拒绝逐项断言。只把槽计数推进到 2047 后等实际 P0 触发，校准采用一帧同步加 1023 次回放。独立[完整 1024 点](rtl/full.txt)未用回放。

[真实 IRQ 主机运行](host/control.txt)按 2048 槽依次验证原因 20、撤权、人工排障确认、恢复启动条件、核灯、全配 34、隔离旧 IRQ、校准 35 新版本成功 1024 点。拒绝后恢复同样通过。当前事务拒绝、掩码和三相和异常仍拦截。CH5 留空，无功率输出。无自动重试或重启。

### P2-3 认可增益

旧 R5F 与 PL 各写死 51200。现由 [e4.json](../../../../simulation/MotorControl/e4.json) 生成，保留精确比较。[MATLAB 参数](parameters/MATLAB.json)与 [Python](parameters/params.json) 78 项相等。[定点头](parameters/motor_params.h) · [生成封存](parameters/generation.json) · [参数负例](parameters/check.txt)。冻结模型 1.175 的 ERT、FOC HDL 与 AN706 预处理逻辑未改，复用原因是变更均在生成入口、手写封装和控制接口。未手改生成 C/SV，未覆盖用户模型。

[正式 C](host/control.txt)与[正式 RTL](rtl/full.txt)接收 51200 并拒绝 51201。[隔离 C](host/alternate.txt)与[隔离 RTL](rtl/alternate.txt)反向验证，PL 摘要 484589603 只在测试目录。7 ↔ 23、15 ↔ 31 核对每相偏置、版本、有效位和 1024 点，[主机请求](host/transactions.json) · [双掩码](host/pair.txt) · [Qt 回读](ui/bus1/experiment.json)。[拟合、第三点与重建](CH5_ZH.md)。

### P2-4 预充跨零

旧逻辑把未确认阶段负半码直接报 STOP_BUS。当前只在完整同槽且所有前置条件有效时继续等待，仍显示无效。半码来自量化，现场噪声待测。[PL 原码与质量](rtl/cancel.txt) · [中断对应记录](host/control.txt)。偏置 100.5，101 → 100 保持输出 0，第二帧换算无效。15930 累积 5000，回到 100 清为 0，再到 15930 重新累计 5000。确认后 100 或确认前 99 报 19，版本异常报 20。持续半码等待到 100001 报 17。精确零仍有效，单独处理。无人工确认不能升功率。

### P2-5 独立双核身份

旧端只发布 A53 身份，现分别编译、发布、校验两核提交。[实际编译与 ELF](implementation/vitis.json) · [主机 C 正反例](host/pair.txt) · [协议](../../../../integration/ps_pl/AX04B_INTERFACE.md)。同参数、PL、应用与 ABI 下，单改 R5F 或清空其标识，分别拒绝 MISMATCH / MISSING。STOP 仍可用，对端重启后复查，恢复正确配套可重连。兼容边界见 [E1 邮箱与 E2 重连](host/e1-e2.txt)、[E3 双核](host/e3.txt)及[旧数据回看](ui/recording.txt)。无板端身份实测。

### P3-1 已删除变量

旧 E4 列表未排序时会补齐全部默认量。现先识别布局类型和别名，再按已存成员恢复。[Qt 结果](ui/layout.txt) · [列表](ui/list.png) · [窄窗](ui/narrow.png)。无 experiment 且 manual=False 时只删 ib_a，升级、重连、重启、恢复命名布局都不再补回，仍可搜索添加。保留首次默认、手动排序、收藏和显式空表。

### P3-2 零流窗口

旧条件只看配置。增加反馈态、禁止输出、无参考许可等条件，保留功率阶段趋势。[窗口 JSON](ui/stats/experiment.json) · [同次趋势](ui/stats/zero_to_run.csv) · [导出与回看](ui/recording.txt)。校准前、后、CH5 更新的 tick 为 5000–10000、15000–20000、25000–30000。三窗 ia 各 2 个 PC 样本，均值 0、标准差 0.0625、峰峰值 0.125 A。后续预充、对齐、运行、暂停和结束的 1.25 A 均未混入。PL 计数单列。真实零流和同条件稳定性仍需独立确认。

### P3-3 首故障电流

旧界面直接换算原始峰值。现仅明确有效且数值合法才显示和导出测量值。[1 A](ui/first_peak.png) · [有效零](ui/first_zero.png) · [无效原码 0](ui/first_invalid.png) · [旧记录缺位](ui/stats/legacy.csv)。[故障 JSON](ui/fault/experiment.json)和[趋势](ui/fault/trend.csv)保留原码、首因、采样号、门限及有效位。无效显示未知、测量列留空，旧记录读入时不把无效峰值当作 0 A。速度判断保留。

## 复跑与证据范围

从 t11 根运行 `python verification/experiment/e4/review13/check_evidence.py` 即可[只读复核](check_evidence.py)。[逐帧 CSV gzip](host/interrupts.csv.gz) 来自[主机双核回环](../../../../tests/test_e4_pair.py)，用真实 C 服务、控制中断及模拟寄存器。连续 127 笔请求、57050 帧、启动号 1/1，功率级依次为 0→1→3→7→3→1→3→7→3→1→3→7→3→1→0，保持阶段中继电器不掉。独立 Xsim [时槽](rtl/full_timing.csv)和[边沿](rtl/full_wave.csv)记录 61575609 次检查、10 次启动、保持期间掉落 0 次。另测[边界提交与取消](rtl/cancel_wave.csv)。两种来源不能拼作一次硬件运行。

[Studio 14 项](ui/studio.txt)与[退出相关 7 项](ui/exit.txt)有重叠，不累加。Qt 模拟传输中的重复字母提交值仅为测试标识。实际 C 回环与 Vitis ELF 分开核对。截图、趋势和日志来自离线测试，秒级时间及 PC 延迟不代表板端实时性。复跑使用新目录，不覆盖原数据。示例中的 `$gcc` 为本机 MinGW GCC 完整路径，Qt 使用桌面解释器，进程 PATH 包含该编译器目录。

```powershell
$py = 'D:/Project/AXU5EV/.runtime/studio/venv/Scripts/python.exe'
$env:QT_QPA_PLATFORM = 'offscreen'
$env:QT_SCALE_FACTOR = '1'
$env:PYTHONUTF8 = '1'
$p = '.runtime/e4/r13/profiles'
if (!(Test-Path "$p/formal")) {
  python tests/test_e4_parameters.py --frozen D:/Project/AXU5EV/.runtime/t06_96/run3/formal --output $p
}
& $py tests/test_e4_control.py --cc $gcc --params $p --output .runtime/e4/replay13c
& $py tests/test_e4_control.py --cc $gcc --params "$p/alternate" --cases precharge --output .runtime/e4/replay13alt
& $py tests/test_e4_pair.py --cc $gcc --profiles $p --output .runtime/e4/replay13pair
& $py tests/test_e42_ui.py -v Interface.test_controls Interface.test_review_list Interface.test_history_and_validity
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
$env:E4_U_Q24 = $m.values.u_q24
./scripts/motor_control_run_rtl.ps1 -Suite an706-e4 -RunDir .runtime/e4/replay13full
./scripts/motor_control_run_rtl.ps1 -Suite an706-e4 -RunDir .runtime/e4/replay13cancel -E4ZeroReplay -E4Cancel
```

隔离增益例把 FOC 路径和参数快照改为 `$p/alternate/formal` 下的对应文件，重新读取上述各变量，使用新 RunDir 执行回放与取消检查。该目录不参与正式打包。
