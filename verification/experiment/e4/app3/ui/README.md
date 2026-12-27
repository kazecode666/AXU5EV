# PR #108 第 10 节 · Studio 界面与离线验收

[kazecode666/AXU5EV #108](https://github.com/kazecode666/AXU5EV/pull/108) · [使用说明](../../../../../docs/MOTOR_CONTROL_STUDIO_ZH.md) · [操作卡](../../E4_2_ZH.md) · [交付索引](../../../../../coordination/tasks/e4_2_preparation.md) · [检查输出](checks.txt) · [窗口与 STOP 回读摘录](windows.json) · [入口核验](desktop.txt)

**仅主机离线。** Windows 上用实际 PySide6 窗口，隔离 INI 和实验根目录。Qt offscreen 抓图，无后加文字和色框。C 代表 A53 / R5F 主机夹具和模拟 PL，Wire 代表替代 TCP 传输的测试对象。画面中的故障、灯态确认、零流、时基和输出均为测试输入。两者都没有连接板卡。未改固件、接口、保护值、PI、模型或配套包。

## 同操作阶段对照

改前先在 `7e166f3711e52fca5018a1f68287a1d9cb4a2e19` 打开未连接三页、Wire 复位与设备页，并核对[上一轮 C 回环](../review1/README.md)。旧 C 图取上一轮本地原始抓图，保留原报告及标注版。改后图全部来自本轮。表中大窗 1710 × 1020，窄窗 990 × 570，均为逻辑尺寸。点图查看原始 PNG。

| 来源和阶段 | 修改前 | 本轮 |
|---|---|---|
| 断开 · 实时控制 | [旧默认三栏](before-offline.png) | [连接提示、离线记录、空图](offline.png) |
| C · 码 13，人工复位确认 | [左栏重复入口](before-reset.png) | [左上待确认、故障编号和 STOP](reset.png) |
| Wire · 同一复位确认，窄窗 | [旧布局](before-narrow.png) | [100%](narrow.png) · [110%](narrow110.png) |
| Wire · 已开反馈，设备状态 | [编码器反馈](before-encoder.png) | [编码器](encoder.png) |
| C · 三相校准完成 | [采样与校准](before-cal.png) | [五通道、零偏和工程单位](cal.png) |
| C · 第二次开反馈，尚未重新应用 | [保留值与趋势](before-retained.png) | [旧值 1024 与本轮待办](retained.png) |
| C · 校准后波形，STOP 已核对，仍在记录 | [单图与旧控制区](before-stop.png) | [三相与电流和、逻辑核对](stop.png) |
| C · 第二轮趋势回看 | [旧参数区](before-records.png) | [概要与历史底栏](records.png) · [参数表](params.png) |

补充操作顺序见 [系统信息](system.png) → [开始记录](start.png) → [单独核灯](lamp.png) → [校准后观察](waves.png)。另见[核灯前 STOP 后重开](reopen.png)、[采样详情](gains.png)、[窄窗回看](history110.png)。Wire 没有诊断快照服务，编码器页的 NO_DIAGNOSTICS 来自该夹具。C 图展示实际的应用层回读流程。滚动视野可以包含上一轮的点，本次标记、统计窗口和导出按各自记录区分。

## 验收结果

| 入口 | 本轮核对 |
|---|---|
| 启动与连接 | 固定标题 AXU5EV Motor Control Studio。设置保留地址与缩放。设备状态 → 设备概览 → 系统信息显示 `mbdl4-e4-2`、App `0x45344103`、PL `0x45345001`、本地参数版本匹配、`trip_ready=false`。旧候选工具移到设置的通信明细与开发工具，普通启动不载入候选。 |
| 控制与布局 | 单独的 CLEAR、F_Reset、CTRL_EN、RELCON、ENCON。PWM_EN 仅作状态展示。禁驱动和故障输入分别判读。三页、折叠和最大化时检查 STOP 命中控件，窄窗在确认中用鼠标点 STOP，只有一条 STOP，未送复位。断开重连没有重放反馈、模式和授权。100% / 110% 的 STOP 左上坐标分别在大窗 (1551,17)、窄窗 (831,17)，尺寸 134 × 36。 |
| 复位与校准 | 新上电码 13 人工确认一次，分别检查受理、PL 确认、100 帧双高、独立灯态。核灯前 STOP 后重开要求同次供电与本次灯灭，累计复位写入仍为 1。两轮配置 / 校准版本分别 1 / 2、3 / 4，第二轮旧值未放行。掩码 7，1024 点，零偏 10813、10812、10814 count，三相电流和 0。CH5 原码 3656，实测 Udc 为空、FOC 无资格，功率请求 0。 |
| 设备与波形 | 六个分组、旧页号迁移、查看波形跳转、恢复命名布局与收藏、只读和编辑边界。名义增益 3.467907 mA/count、3.051758 mV/count 保留原精度输入与 Q24。验证位置误差只在参考和反馈同时有效时计算，真零、无效点、间隙、游标与区间统计分开。暂停刷新时记录继续。协议无 PWM 占空比，此项不可绘制。 |
| 记录库 | 单击摘要、双击或“打开记录”、分类及检索、同类叠加、不同类型拒绝、分析、备注、PNG / CSV、索引恢复。切换行取消旧 CSV 读取，选择项与已开波形不一致时清空波形和底栏。回看实时监视须另行展开。接口测试保留专用判读，丢回执断线可看原始错误，控制会话已清空。 |

### 两轮独立停机

[数据摘录](windows.json)从本轮原始 experiment.json、trend.csv 和 export_001.csv 读取，保留源趋势 SHA-256、窗口起点、CSV 标记和 STOP 原始字段。两次回执均为 stop_pending，后续在相同启动对上分别取得新状态和新采样。两份 118 列 CSV 重开导出后按字段逐行相等。

| 轮 | 新帧 | 复位事件 | 回执帧 → status 帧 → sample 帧 | 回执 tick → sample tick | 结论 |
|---|---:|---:|---|---|---|
| 1 | 59 | 1 | 29292 → 29302 → 29312 | 146460000 → 146560000 | 逻辑通过 |
| 2 | 37 | 0 | 54972 → 54982 → 54992 | 274860000 → 274960000 | 逻辑通过 |

缺项、同帧、跨启动、首个矛盾、后续正常帧、计数回绕有独立用例。模拟许可配置下还核对暂停、带电待机、正常停止和 STOP 抢占。任何逻辑通过都不能证明触点、六路引脚或母线状态。

### P3-3 同次反馈只重开趋势

不开新反馈、不额外 STOP、不强制重校。建档时保存当时已确认的配置对象。首个匹配点可计入统计，窗口来源独立记录。失效后相同配置重新取得有效点只恢复统计。实时事件、JSON、CSV、回看均核对。三份均在 STOP 前结束，最后一次回看前一份文件时当前记录继续。

| 趋势 | CSV 行 | 首个有效 tick 和来源 | 窗口内 ia 有效点 |
|---|---:|---|---|
| 初次应用 | 23 | 72210000 配置生效 | 4 |
| 应用后重开，再校准 | 12 | 94260000 记录前已生效，112010000 校准生效 | 5、4 |
| 校准后重开 | 11 | 136510000 记录前已生效 | 11 |

点率取当前记录页的相对时标和独立帧。夹具显式推进模拟 PL，趋势图显示的平均点率会与 PC 实际轮询频率不同。PC 趋势约 10 Hz、控制器 Trace 约 500 Hz、发布约 1 kHz、控制 10 kHz 分开理解。

## 可复核范围

使用快捷方式指定的 Python，设置 `QT_QPA_PLATFORM=offscreen`、`QT_SCALE_FACTOR=1`、`PYTHONUTF8=1`。主机 C 用已有 MinGW 和本地夹具输入。测试各用独立输出目录。下表按用例去重，分步复测不重复累计。见[输出摘录](checks.txt)。

| 脚本 | 范围 |
|---|---|
| [test_e42_ui.py](../../../../../tests/test_e42_ui.py) | 4 项分别用 STUDIO_TEST_SCALE=100、110，调用生产缩放函数，实际 DPR 1.0、1.1 |
| [test_e42_flow.py](../../../../../tests/test_e42_flow.py) | 3 项 C 回环，核灯前 STOP、只重开趋势、完整两轮。最后一项加验连接第一屏即显示等待校准 |
| [test_e4_studio.py](../../../../../tests/test_e4_studio.py) | 10 项，禁驱动、模拟控制、确认过期、故障首因、禁止重放 |
| [test_e42_recording.py](../../../../../tests/test_e42_recording.py) · [test_e42_stop.py](../../../../../tests/test_e42_stop.py) | 10 + 8 项，统计窗口、事件、水位与回读完整性 |
| [test_motor_control_studio.py](../../../../../tests/test_motor_control_studio.py) | 16 项，按日志所列 StudioTests 方法分组指定，给每组独立的 --output 目录 |
| [test_e3_studio.py](../../../../../tests/test_e3_studio.py) | 9 项，接口会话、断线、STOP 和跨固件工作区 |

另外只读扫描原有 2 个 E3 测试目录和第 9 节两轮完整归档，前后 11 个文件 SHA-256 相同。原始测试根为 `.runtime/e3/filter-probe-53efd13b21764ce1ac6fd0512031cca8` 和 `.runtime/e4/app3/06253c2d243d4f7daef65520c947747f/records`。另从仓库原位打开旧 E4 趋势及 AN706 Trace，逐字节不变。

开发中发现并复核了旧联锁默认分组断言、确认行与空图提示滞后、窄窗详情被挤压、丢回执归档定位等问题。一次反馈开启测试等候超时，保留原超时与新鲜度判据，缩小确认时刷新范围后全组通过。两个通用测试写同名 invalid.csv 时按组隔离目录。第 9 节仓库中的 trend.csv 是跨轮节选，缺正式趋势有效列，改用完整归档核对，未放宽解析。试跑输出及失败日志保留在本机 `.runtime/e4/app3/ui10/`。

### 桌面与现场边界

- **Windows 快捷方式与代码加载通过。** 读取真实 Motor Control Studio.lnk，前后哈希一致。解释器 `D:/Project/AXU5EV/.runtime/studio/venv/Scripts/python.exe`，参数 `-m scripts.motor_control_studio`，工作目录 `C:/Users/lww/.codex/worktrees/t11/AXU5EV`。未指定 --e4-config，默认用该树 scripts/motor_control_studio/e4_motor.json。用相同工作目录和解释器经 runpy 执行模块入口，在事件循环前核对窗口、无 worker、模块路径和 [app3 清单](../manifest.json)。[原桌面报告](../desktop.md)仅保留作历史。
- **Windows Shell 双击、显示器 DPI 与现场均 NOT_RUN。** 无实板、JTAG、下载、上电、运动或实物测量。未修改桌面入口或个人设置。保留 Draft 等待复审。
