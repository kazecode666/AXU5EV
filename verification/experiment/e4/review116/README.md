# E4-4B · Qt、模型与双核离线联测

> [R1 更新与复审结果](r1/README.md) · [当前双核配套清单](r1/manifest.json)。下文保留 R1 前的验收记录，d6 及 e4_03 继续复用。

[使用操作卡](CARD.md) · [位置页及波形](SCOPE.md) · [003/004 实录](REPLAY.md) · [控制器回环](CONTROL.md) · [模型与限速](MODEL.md) · [PL 验证](PL.md) · [配套清单](manifest.json)

本页截图为 Windows 原生 Qt 窗口或隔离的 Qt + C 回环。回环使用真实 Studio 操作控件、localhost 以太网服务、A53 / R5F 源码及 ERT 1.179，夹具提供模拟 PL、编码器和电流。硬件连接、实际 PWM、机械响应、负载与制动均为 `NOT_RUN`。

## 一次准备到结束本轮

使用 [test_e42_flow.py](../../../../tests/test_e42_flow.py) 的 `test_continuous_motion` 和 [e44_controls.py](../../../../tests/e44_controls.py) 操作实际按钮、数字框、记录面板和打包对话框。单次运行的证据位于 t11 的 `.runtime/pr116/joint10.log` 及 `.runtime/e4/qt_unified/65a50832d47d484fa096bee3d4519a23`。图中趋势为夹具推进的 PL 时间，PC 计时包含界面操作和等待。

| 实际操作 | 验证与截图 |
|---|---|
| 命名、开启趋势、反馈核灯、1024 点零偏、手动应用原 CH5 和行程基准 | [准备供电](ui/power.png)时尚未选模式。G24 57638、B16 16013616、有效掩码 23。核对三相版本与零偏保持。CLEAR、ARM、RELAY、CONTACT 各一次，均模式 0，未自动选择或吸合。供电事件无“给定 #0”。[录制时展开 ADC](ui/adc.png)，导出精简 CSV，原表头不变。 |
| [初始对齐](ui/alignment.png)后回 READY | 42,000 拍，切角与正常退出分别确认。[对齐与阶段测速](ui/origin.png)的模拟编码器静止。实录偏置另见 [003](REPLAY.md)，负行程与 99/101 mA 卸流注入见[控制器验证](CONTROL.md)。 |
| 电流 → 速度 | 每段重新应用、使能、手动启动。电流 id=0.08 A，iq=0.05→−0.04 A，已用 QEP 角。速度 −30 mm/s，暂停绘图时下调到 10，趋势计数继续，记录过渡并等待参考到 −10。再升至 30 后[采用与编辑值](ui/limits.png)仍为 −10 mm/s。 |
| 位置启动保持 → 往复 → 到位保持 | 启动时 x_rel=0.25 mm。切页未发命令。[预览](ui/plan.png) A=0.25、B=1.25 mm，停留 300 ms，V=26、v_pos=28 mm/s，A=100 mm/s²，J=500 mm/s³。只发一次 PTP。[本段运行](ui/position.png)时将下次 V 改为 15，当前仍为 26。该图停在主动注入反馈位移前，可见参考与静止反馈偏离。随后分别注入 +1、−1 mm，控制器判定到位、换向并[回 A 完成 1 次](ui/arrived.png)。 |
| 回 READY → 结束本轮 → 结束趋势 | 核对新状态及新采样的输出关闭回读，停机检查 passed。连续趋势共 381 帧，定位列表 24 项。[按 PL 时间定位并选择本轮](ui/round.png)，核对 3 个记录均已保存。 |

### 同轮两窗

| 捕获编号 | 掩码与触发 | 首末 tick | 点数 | 首末间隔 |
|---|---|---|---:|---:|
| 1 | 47，对齐进入卸流 | 482625000～483630000 | 202 | 20.1 ms |
| 2 | 31，电流启动 | 682870000～684145000 | 256 | 25.5 ms |

两窗均从触发拍开始，步长 5000 tick，无漏拍。第一窗回 READY 提前结束。保留 ARM、继电器和心跳，PWM 与驱动关闭。未存前下一窗不可用。两次下载完成后仍是原趋势对象。回读 `round.zip` 的 6 个成员并验 CRC，三个清单均为同一名称、轮次 `27020abea6b54bd6969c1bda796db518`、boot/net_boot 1/1，三份原始文件对应一段趋势与两段 Trace。

### 中断、拒绝与取证

- [重连测试](../../../../tests/test_e4_recover.py)覆盖普通 Trace 断线恢复，保留原目录与轮次。仅改变文件时间戳、仅改变大小均阻止覆盖，保留原文件另名重下后才带已保存编号准备下一窗。高速下载中的 STOP 抢占、部分下载重试及未落盘防覆盖见[双核测试](CONTROL.md)。
- [Studio 的 9 项定向用例](../../../../tests/test_e4_studio.py)核对默认禁止与 STOP、故障速度有效性、预充 / 运行 / READY 结束、位置首次保持、直接与后续拒绝恢复、app15 / app16 只读与 STOP。`.runtime/pr116/wire3.log` 共 9 项通过。
- 电压开环[模拟 B 相过流](ui/fault.png)，首故障 13、相别 2、带符号 −500×58182 Q24，门槛 25165824 Q24。[提前结束短窗](ui/fault-history.png)保留缺控制回读和故障附件。故障 17 的原实录与新注入分开核对。
- 并行构建时曾复现切换模式及集中编辑引发的状态过期。位置页不再同步重建隐藏的实时图，切换信号组合时合并绘图更新，预览实时校验、同一批输入只画最后一次。保留 350 ms 有效期，失效后不恢复运动授权。Qt 测试等新状态及采样后单击，按下与松开之间刷新一次，核对没有漏发或重复提交。

## 最终界面复测

事件标记在切换波形组时移至新主图，过期标记随线销毁。用同一批 15 个事件切换电流、速度、电压，核对图层归属、标签、首故障相别、采样时刻和不重叠。此前在同一 Python 进程连续关闭和新建多个窗口时曾发生 pyqtgraph 已移除标签的绘制回调异常，最终批次没有该异常。

`.runtime/pr116/accept2.log` 11/11 通过，未跳过。覆盖位置页、短程斜坡、003/004、实时与 ERT、图例及故障标签共 7 项，以及以下 4 项 Qt + 双核 C 回环。截图为上面的单轮验收与以下复测各自的窗口。PC 趋势帧数随夹具运行时间变化。

- 复测连续任务得到 179 个 PC 趋势帧、24 项定位，轮次 `d84e40d9eef14253982d09017e20a7fe`。两窗分别为 339825000～340830000 和 377120000～378395000 tick，仍为 202 和 256 拍。6 个 ZIP 成员 CRC、轮次及落盘状态一致。
- [电压与三相](ui/polarity.png)、[固定角电流](ui/current.png)、初始对齐、编码器角电流、[速度正反向](ui/speed.png)、位置启动和在线更新后正常结束。[新给定实际采用触发](ui/history.png)保存及回看 256/256。
- 模拟 B 相故障，核对锁存、STOP 后下载、关联故障记录与打包。
- CH5 提案正常、无行程基准、仅趋势及错误增益回读分别核对，G24+1 不能当作已应用。阶段 3～8 注入三相和约 +125/−198 mA 稳态与单拍脉冲，正常对齐 → READY → END，导出启动窗 256/256，保护启用列贯穿对齐。

在 t11 仓库根使用 Studio 环境。CH5 文件只读复制到隔离目录。需将本地 MinGW 的 bin 加入本次进程 PATH，模型 CSV 由 [ERT 夹具](MODEL.md)生成。

```powershell
$env:PYTHONPATH = 'tests'
$env:QT_QPA_PLATFORM = 'offscreen'
$env:PYTHONUTF8 = '1'
$env:E4_PACKAGE = 'D:/Project/AXU5EV/.runtime/e4/d6/package'
$env:E4_TEST_PENDING = 'D:/Project/AXU5EV_Experiments/CH5标定/待下发/P3.json'
$env:E4_FIELD_RECORDS = 'D:/Project/AXU5EV_Experiments/03_驱动与 PWM'
$env:E4_ERT_MOTION = '.runtime/pr116/model4/motion.csv'
$py = 'D:/Project/AXU5EV/.runtime/studio/venv/Scripts/python.exe'
& $py -B -m unittest -v test_e46_scope test_e44_markers.Waveforms.test_voltage_and_phases test_e44_markers.Waveforms.test_trip_marker test_e42_flow.Flow.test_voltage_fault_trace test_e42_flow.Flow.test_continuous_motion test_e42_flow.Flow.test_five_modes test_e42_flow.Flow.test_app17_delivery
```

## 桌面与整套回退

Windows 桌面原有 `Motor Control Studio.lnk` 指向 `D:/Project/AXU5EV/.runtime/studio/venv/Scripts/python.exe -m scripts.motor_control_studio`，起始目录为 t11。用该快捷方式启动，给本次进程附加离线 Qt 检查，核实实际载入 t11 的 window.py，固件绑定 `8759e8b`。切换实时和位置页期间没有创建通信线程。核对[桌面 2536×1384](ui/desktop.png)和[窄窗口 1030×655](ui/desktop-narrow.png)中的全局 STOP 和导航，窗口正常退出，日志 `.runtime/pr116/entry1/result.json`。另见[最小尺寸与控件操作](SCOPE.md)。

- 当前配套为 `D:/Project/AXU5EV/.runtime/e4/d6/app17`，见 [Auto 与 Manual](../../../../README.md#e4-vitis-debug)。不混用其他目录的 BIT、XSA、平台、FSBL、ELF 或 Studio。
- 回退时关闭当前 Studio，使用同一根目录下的 `d5/app16` 以及 `app16-studio-b354031/Motor Control Studio app16.lnk`，后者为合并基线的独立脚本快照。该处另存 P3.json，当前待下发文件与备份逐字节相同，SHA-256 为 `ebb60788bccaff336eecbeaa81747bb35067916453c8756188f513a6b6b5b9ad`。无需切换或改写当前桌面入口。
- d5 的[原清单](../review115/manifest.json)与本地 app16/manifest.json 相同。开始和交付时核对 26 项，25 项逐字节相同，包括硬件、平台 FSBL 与双核 ELF。唯一原有差异为 `network/_ide/launch.json`，当前文件 SHA-256 为 `f13aea33d9954c91d4bdf445aaeeeb524c408a652ac04900fc46abe461414ac9`。仅规范 BIT、FSBL 路径分隔符和未启用的 psuInitTclFile，恢复出与原清单完全一致的 `app16-studio-b354031/launch.original.json`，SHA-256 为 `f52b6d0d1aad4009053e75a9ba6c34461beda007a0bd807b583342d39bf90479`。保留在用启动配置，未写入 d5。
