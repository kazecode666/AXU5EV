# AXU5EV 当前交接 · E4-4B 伺服退出与波形

**[kazecode666/AXU5EV #117](https://github.com/kazecode666/AXU5EV/pull/117) · Draft 待人工 Review**　分支 `codex/e4-servo-exit-and-scope`，基线为已合并 #116 `f504832`。Studio `63ab81a` 沿用 t11 及原桌面入口。保留另一工作树的本地模型与实验原件。

[操作卡](../verification/experiment/e4/review117/CARD.md) · [验证与截图](../verification/experiment/e4/review117/README.md) · [清单](../verification/experiment/e4/review117/manifest.json) · [工作区](../docs/WORKSPACE_GUIDE_ZH.md) · [Studio](../docs/MOTOR_CONTROL_STUDIO_ZH.md) · [接口](../integration/ps_pl/AX04B_INTERFACE.md)

- 当前 d6/app18，双核 `86a90d8`，schema 8，沿用 e4_03（1.179）、平台、BIT、XSA、FSBL 及参数。已核对两项启动配置和双核 ELF。回退要配对 d6/app17、双核 `090ed6f` 与本地 `app17-studio-f504832`。保留 [#116 交接](https://github.com/kazecode666/AXU5EV/blob/f50483232d48da9f15782d0201269bfc051296b7/coordination/HANDOFF.md)。
- 正常退出修复覆盖卸流和关 PWM 提交前复核。回读、低速、给定归零和独立保护保留。运行许可一次申请，人工预充和触点确认保留。正式伺服使能按需先对齐再连续接管。停止运动、单关 PWM、下使能、结束本轮、STOP 分开操作。
- 实录 005 为全程和故障 17，006 为对齐卸流，007 为故障前 22.5745 秒的电流阶跃。原件与本机 ZIP 留存，按动作回看。偏移原因未定，不重定零偏。保留 CH5 原始三点和原提案，现场确认同一测量链后人工复核。
- 本次只有主机离线验证与 app17 实录回放。板卡、JTAG、下载、供电、运动与 ARM 实测均 `NOT_RUN`。交人工审查后另行安排。先核查真实 ENCON、PWM 与断能、相电流和独立测量，再在同一机械基准下确认对齐位置、偏置重复性、双向响应。按计划复测电流退出、速度方向跟随、位置就地保持、单次和往复、停止与同轮归档。

## 历史记录

[d5/app16 交接](https://github.com/kazecode666/AXU5EV/blob/b354031e1b08d4d5d6997f2fd17bb3c64a2b3a45/coordination/HANDOFF.md) · [d4 交接](https://github.com/kazecode666/AXU5EV/blob/4601fd70a9f70904b407c3364c9e6c8f7092fe2d/coordination/HANDOFF.md) · [d4/app15](../verification/experiment/e4/review114d/README.md) · [历史索引](tasks/e4_2_preparation.md)

**[app7 两次码 20](../verification/experiment/e4/e4_3a_app7_field.md)**　两次均已完成零偏，PC 未采到首故障帧的三相和。接表是否相关未确定。1.48 V / 481 count 只作观察。保留 [app6 的 −30 mm/s 速度保护记录](../verification/experiment/e4/e4_3a_field.md)。100 mA 三相和仅用于每次 1024 点零偏验收。通过后所有阶段只显示与记录，含正式预充、ARM、对齐、运行及退出。相峰值、速度和其他保护保留。第二轮 d4 已增加独立 RELCON 控制，由现场人工核实预充，一次点击请求。无自动判定，未核实不得请求。PS 更新许可，PL 强制关闭驱动和桥臂。实机 CH5 下发与回读待核，功率未放行。
**E4-3A 实机记录**　[两份 app6 记录](../verification/experiment/e4/e4_3a_field.md)分别锁存原因 23、原始码 8 和原因 14、速度 −30 mm/s。后者达到阈值，动子是否被碰未证实。清锁存与再上电灯灭据操作者报告，未取得该次重开的原始码。B 记录以通信超时结束，最终停机与物理断能待核。app6 当时未取得有效 CH5 点。禁止把 1.47 V、旧轮约 12 V 或名义 ADC 端电压当标定点。功率未放行。
