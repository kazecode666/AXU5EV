# E2 · 单轴 MBDL4 双核完整控制功能迁移

仓库 `kazecode666/AXU5EV`，分支 `codex/e2-dual-control`，起点 `bbd5b48f5a19b0f77e714078758799e5338c3271`。承接 [#99](https://github.com/kazecode666/AXU5EV/pull/99) 的[双核计划第 7 步](a53_gem3_studio.md)及 [#93](https://github.com/kazecode666/AXU5EV/issues/93)。本地 Codex 在本 PR 上直接实施、构建并提交，云端复审，操作者安排现场联调和合并。

## 目标与基线

让原有 Motor Control Studio 通过 A53_0 操作 R5F_0 的单轴 MBDL4 控制器，保留原来手动分步控制和反馈记录。交付可在 Vitis 启动的配套双核应用。完整实现控制路径，现场第一轮只做无功率联调。

先读 [协作规则](../../AGENTS.md)、[交接](../HANDOFF.md)、[ro8 构建说明](../reports/a53_ro.md)和 [E1 记录](../reports/a53_e1.md)。在现有 Windows 工程核对分支、未提交模型和实验数据，保留本地修改。#98 的文档整理不阻塞本任务。保留原单核 MBDL4_CONTROL 和双核只读 ro8 的独立启动入口。

- A53_0 独占 GEM3、PHY、lwIP 和 TCP，解析协议、转发请求、组装回执。R5F_0 前台接收并调用现有控制函数，10 kHz 中断继续处理实时控制与保护，不等待网络或核间回执。
- 复用 [共享区](../../firmware/a53_ro/link_ro.h)、[A53 读端](../../firmware/a53_ro/reader.inc)和 [R5 发布端](../../firmware/a53_ro/publish.c)。区分 E2 的构建身份和协议能力，布局变更同步更新两端 ABI。保留两核启动代号、序号和数据有效性判断。
- 沿用已核对的 MBDL4 + AN706 硬件，应用 `0x4158520d`、PL 接口 `0x41584205`。复用现役模型、PL、参数、PI、对齐和限位逻辑。保留 [motor.json](../../scripts/motor_control_studio/motor.json) 中的 `trip_ready=false` 与固件保护。未配置时应能联调反馈、观察拒绝原因，不能通过修改 UI 或填测试阈值启动。

## 实施顺序

以[现有 TCP 分发](../../firmware/r5/motor_control/ethernet/motor_control_ethernet.c)、[R5 控制入口](../../firmware/r5/motor_control/ax04b/ax04b_main.c)及 [Studio 客户端](../../scripts/motor_control_client.py)为准。尽量共用现有解析、判定和状态显示。

| 次序 | 功能 | 做到什么程度 |
|---|---|---|
| 1 | 控制请求与回执 | 区分 PC 请求号、核间请求号、R5 请求号和给定版本。普通命令按序执行一次，返回 R5 的决定、版本与状态。R5 保留请求序号校验，A53 单独重启后仍能提交新命令。重连不重放旧给定。 |
| 2 | STOP 与心跳 | STOP 优先于普通请求和记录传输，取消未执行的旧控制请求。显式 STOP 保留 R5 回执和后续反馈确认，后续 MBDL4 输出位与停止状态应一致。区分暂停、STOP、故障清除和复位。仅转发有效控制会话的显式 `drive-heartbeat`，由 R5 自行处理超时。普通轮询、A53 存活及历史下载均不续期。 |
| 3 | 无功率反馈 | 接入现有 AN706 配置、读取、零偏校准及取消/清除，QEP 反馈开启、位置速度、诊断与标定结果。保留原始值、有效位、操作票据和时间戳。 |
| 4 | 单轴正常控制 | 迁移选择、确认、给定、行程零点、清故障、`ARM_MBDL4`、继电器、驱动使能、对齐、手动启动、暂停和停止，保持原有模式和复位权限。旧 ARM 继续拒绝。保留对齐、速度和位置模式下的电流内环，独立 CURRENT 测试模式沿用原构建限制。 |
| 5 | 记录与 Studio | 接通 `trace-start/status/stop/read`，核对 R5 前台采集服务、冻结记录和分段下载，保留运行中下载限制。PC 趋势继续可用。区分原单核、E1 只读和 E2 控制三种身份，按真实状态显示可用操作和拒绝原因。 |

[Studio 通信线程](../../scripts/motor_control_studio/worker.py)和[操作窗口](../../scripts/motor_control_studio/window.py)需要一起调整。收到连接中断或核重启时清除旧操作状态，恢复连接后重新握手，保留人工 Start。静默断网时依靠 R5 控制心跳到期撤权，不能假设一定收到 TCP 断开回调。E1 的 50 ms 是显式 STOP 回执等待预算。

## 验收和交接

- [ ] **主机联调** 复用[以太网测试](../../tests/test_motor_control_ethernet.py)和 [Studio 测试](../../tests/test_motor_control_studio.py)，跑通实际转发、R5 决策和 Studio 回显。覆盖正常操作、默认保护拒绝、STOP、心跳中断及重连后不自动启动。通过原有离线夹具验证需要许可的正常控制路径，测试数据留在夹具内。
- [ ] **实际构建** 参考 [ro8 脚本](../../scripts/a53_ro.py)和[产物检查](../../scripts/check_a53_ro.py)，使用本机 Vitis 2026.1 和同一匹配 XSA，在新输出目录构建两份 ELF，核对链接映射、共享区和网络归属。提供独立手动启动项、Studio 命令和原候选回退路径。保持原有双核启动顺序，说明两核各自命中 main 后如何继续。
- [ ] **本地提交** 按功能提交到本分支，在 `coordination/reports/e2_dual_control.md` 和 PR 评论中给出实施 SHA、命令支持情况、测试结果、配套产物位置及首次无功率联调步骤。明确哪些是离线结果、哪些仍待实测。遇到本地依赖缺失时继续完成可独立实施的内容。
- [ ] **后续现场** 由操作者安排。先核对 E2 身份、反馈配置和回显、模式与版本、保护拒绝、STOP、历史记录与重连。正常联调时顺带记录网络负载下的 R5 时间和 overrun 区间增量。E1 已收尾，不重复追查启动累计 290438，不重做无关专项。

本次交付停在 Draft 复审。不执行板卡连接、JTAG 下载、上电、使能、运动或合并。实际闭环和功率操作另行安排。
