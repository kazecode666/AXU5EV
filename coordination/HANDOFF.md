# AXU5EV 当前交接 · E4-4B 连续实验

**[kazecode666/AXU5EV #116](https://github.com/kazecode666/AXU5EV/pull/116) · Draft 待审**　#115 合并基线 `b354031`，本轮分支 `codex/e4-continuous-motion`。使用 `C:/Users/lww/.codex/worktrees/t11/AXU5EV` 与原桌面入口。另一个工作树 `D:/Project/AXU5EV` 的本地模型与实验记录原样保留。

[操作卡](../verification/experiment/e4/review116/CARD.md) · [交付索引](tasks/e4_continuous_motion.md) · [配套清单](../verification/experiment/e4/review116/r1/manifest.json) · [工作区及回退](../docs/WORKSPACE_GUIDE_ZH.md) · [实时接口](../integration/ps_pl/AX04B_INTERFACE.md)

## 待审和待现场核查

- [R1 五项离线复核](../verification/experiment/e4/review116/r1/README.md)已完成，待人工复审。双核和桌面 Studio 绑定 `090ed6f`。在原 app17 内只更新应用，沿用 d6 和 e4_03（1.179）。原配套清单仍留在 [R1 前验收记录](../verification/experiment/e4/review116/manifest.json)。

- 使用 `D:/Project/AXU5EV/.runtime/e4/d6/app17`，network 的 Auto 和 Manual 均指向 d6，先 R5F_0 后 A53_0。d5/app16 完整保留，回退时换回同套硬件、平台、ELF 及独立 Studio 快照。实机、JTAG、上电和实际 PWM 均为 `NOT_RUN`，需另获现场许可。
- [003 趋势、004 启动窗与故障 17](../verification/experiment/e4/review116/REPLAY.md)表明控制器已对齐并切角，随后在退出卸流阶段超时。仅在正常对齐降流完成且关 PWM 前，移除单相静止电流峰值门槛，保留低速、零给定、有效反馈与独立保护。功率退出与首故障逻辑仍需现场复核。
- 保留 A/B/C、三相统一取反、QEP、PI、周期和死区。[CH5 原三点](../verification/studio/ch5_recovery.md)由 app11 产生，app16 待下发文件原样保留。核实同套实物后手动应用，确认 G24 57638、B16 16013616、CH1～3 零偏与版本。电源待机电流、单相峰值、三相和分开测量。
- 一次准备后手动吸合、核对触点，再选初始对齐。10 s 仅提醒准备时长。44～50 V 仅使能前提示。运行上限默认 20，可申请 1～30 mm/s。对齐与常规模式均按有效测速绝对值 ≥ 100 mm/s 判停。未验证实机峰值与制动能力，增速前必须复核两端余量、延迟、正常减速、退出耗时与失能滑行。
- READY 无主动保持，可保存单窗并换模式。每次独立应用、使能、手动启动。故障、STOP、失联、基准丢失都不自动恢复。确认独立断能并保留首因证据。下次先核对两零点、偏置重复性、相序和正反向响应，再按现场审查结论安排实验。按 PL tick 关联整轮趋势和短窗，原始文件只留本机。

## 历史记录

[d5/app16 交接](https://github.com/kazecode666/AXU5EV/blob/b354031e1b08d4d5d6997f2fd17bb3c64a2b3a45/coordination/HANDOFF.md) · [d4 交接](https://github.com/kazecode666/AXU5EV/blob/4601fd70a9f70904b407c3364c9e6c8f7092fe2d/coordination/HANDOFF.md) · [d4/app15](../verification/experiment/e4/review114d/README.md) · [历史索引](tasks/e4_2_preparation.md)

**[app7 两次码 20](../verification/experiment/e4/e4_3a_app7_field.md)**　两次均已完成零偏，PC 未采到首故障帧的三相和。接表是否相关未确定。1.48 V / 481 count 只作观察。保留 [app6 的 −30 mm/s 速度保护记录](../verification/experiment/e4/e4_3a_field.md)。100 mA 三相和仅用于每次 1024 点零偏验收。通过后所有阶段只显示与记录，含正式预充、ARM、对齐、运行及退出。相峰值、速度和其他保护保留。第二轮 d4 已增加独立 RELCON 控制，由现场人工核实预充，一次点击请求。无自动判定，未核实不得请求。PS 更新许可，PL 强制关闭驱动和桥臂。实机 CH5 下发与回读待核，功率未放行。
**E4-3A 实机记录**　[两份 app6 记录](../verification/experiment/e4/e4_3a_field.md)分别锁存原因 23、原始码 8 和原因 14、速度 −30 mm/s。后者达到阈值，动子是否被碰未证实。清锁存与再上电灯灭据操作者报告，未取得该次重开的原始码。B 记录以通信超时结束，最终停机与物理断能待核。app6 当时未取得有效 CH5 点。禁止把 1.47 V、旧轮约 12 V 或名义 ADC 端电压当标定点。功率未放行。
