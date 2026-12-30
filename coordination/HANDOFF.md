# AXU5EV 当前交接 · E4-5A

**[PR #118](https://github.com/kazecode666/AXU5EV/pull/118) · Draft 待人工审查**　分支 `codex/e4-remove-idle-current-gate`，基线 [#117 合并后 c45aff8](https://github.com/kazecode666/AXU5EV/blob/c45aff840049397f76f882ea3cada5c01f6eb80f/coordination/HANDOFF.md)。第 8 节审查基准 `4178a89`，Studio `e7d97d8`、`7c60987`。第 9 节审查基准 `16c8261`，Studio `e0c2dc4`。保留 t11 桌面入口和另一工作树本地差异。

[任务索引](tasks/e4_remove_idle_current_gate.md) · [操作卡](../verification/experiment/e4/review118/CARD.md) · [第 8 节验证](../verification/experiment/e4/review118/app20/README.md) · [第 9 节验证](../verification/experiment/e4/review118/app21/README.md) · [清单](../verification/experiment/e4/review118/app21/manifest.json) · [实测与 app19 记录](../verification/experiment/e4/review118/README.md) · [配套及回退](../docs/WORKSPACE_GUIDE_ZH.md) · [Studio](../docs/MOTOR_CONTROL_STUDIO_ZH.md) · [接口](../integration/ps_pl/AX04B_INTERFACE.md)

- 当前配套 d6 / e4_03（1.179）/ app21，双核来源 `ea188a7`，schema 8。保留 app19、app20 原目录和清单作对照。原 d6/app18 与 `app18-studio-c45aff8` 可整套回退。当前入口对 app18、app19、app20 仅观察与 STOP。
- app18 008/009 同轮实录确认故障 22 为关 PWM 首拍 B 相绝对值超过旧门槛，原件和 ZIP 在本机。app17 故障 17 见 [#117 记录](../verification/experiment/e4/review117/README.md)。不据此修改零偏、PI 或模型。
- app19 撤销单相静止电流判据，退出残速、参考及给定偏差仅告警。控制与输出回读及独立保护仍有效。两页上下使能各一次，按 PWM 实际逻辑核实。下使能回 READY，保留继电器及有效反馈与对齐。停止运动仍使能。未开记录也可人工确认应用同链 CH5。
- app20 在新位置节拍交接 HALT 和快速再使能。调试授权中断后，仅同次受理的 ENCON 开、PWM 关回读可触发一次 PAUSE。新使能回读确认后撤去上一轮告警，历史标记保留。同链同配套的最新合格 CH5 回读记录优先于待下发 P3。
- app21 复用速度环复位。READY 首拍可直接请求伺服，速度或位置模式在速度环实际采到复位后接管。HALT 不清积分。首拍再使能时恢复 PWM 后旧给定残留由 4/6 降为 0/6，延后 2 ms 对照仍为 0/6。[逐拍对照](../verification/experiment/e4/review118/app21/speed_pi.csv)记录模拟 PL 给定。
- 实机、JTAG、下载、上电、运动和真实停机响应均 NOT_RUN。人工审查后另行安排现场复测，先核对实际输出和独立测量，再核对电流退出与重复使能、速度、位置、PTP 和正常结束。实际静止与断能须现场独立核实。

## 历史记录

[d5/app16 交接](https://github.com/kazecode666/AXU5EV/blob/b354031e1b08d4d5d6997f2fd17bb3c64a2b3a45/coordination/HANDOFF.md) · [d4 交接](https://github.com/kazecode666/AXU5EV/blob/4601fd70a9f70904b407c3364c9e6c8f7092fe2d/coordination/HANDOFF.md) · [d4/app15](../verification/experiment/e4/review114d/README.md) · [历史索引](tasks/e4_2_preparation.md)

**[app7 两次码 20](../verification/experiment/e4/e4_3a_app7_field.md)**　两次均已完成零偏，PC 未采到首故障帧的三相和。接表是否相关未确定。1.48 V / 481 count 只作观察。保留 [app6 的 −30 mm/s 速度保护记录](../verification/experiment/e4/e4_3a_field.md)。100 mA 三相和仅用于每次 1024 点零偏验收。通过后所有阶段只显示与记录，含正式预充、ARM、对齐、运行及退出。相峰值、速度和其他保护保留。第二轮 d4 已增加独立 RELCON 控制，由现场人工核实预充，一次点击请求。无自动判定，未核实不得请求。PS 更新许可，PL 强制关闭驱动和桥臂。实机 CH5 下发与回读待核，功率未放行。
**E4-3A 实机记录**　[两份 app6 记录](../verification/experiment/e4/e4_3a_field.md)分别锁存原因 23、原始码 8 和原因 14、速度 −30 mm/s。后者达到阈值，动子是否被碰未证实。清锁存与再上电灯灭据操作者报告，未取得该次重开的原始码。B 记录以通信超时结束，最终停机与物理断能待核。app6 当时未取得有效 CH5 点。禁止把 1.47 V、旧轮约 12 V 或名义 ADC 端电压当标定点。功率未放行。
