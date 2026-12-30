# E4-4B · 连续实验与位置控制交付索引

[执行任务书与验收项](https://github.com/kazecode666/AXU5EV/pull/116) · [基线 #115](https://github.com/kazecode666/AXU5EV/pull/115) · [交接](../HANDOFF.md) · [工作区及回退](../../docs/WORKSPACE_GUIDE_ZH.md)

**Draft，待人工审查。** 分支 `codex/e4-continuous-motion`，本地源码及桌面 Studio 起始目录 `C:/Users/lww/.codex/worktrees/t11/AXU5EV`。新配套 `D:/Project/AXU5EV/.runtime/e4/d6/app17`，旧版为同根的 `d5/app16` 和独立 Studio 快照。实机、JTAG、上电和实际 PWM 均为 `NOT_RUN`。

| 目的 | 入口 |
|---|---|
| R1 复审 | [五项整改、定向用例及截图](../../verification/experiment/e4/review116/r1/README.md) · [双核 090ed6f](../../verification/experiment/e4/review116/r1/manifest.json) |
| 操作与审查 | [同轮操作卡](../../verification/experiment/e4/review116/CARD.md) · [Studio 手册](../../docs/MOTOR_CONTROL_STUDIO_ZH.md) · [Vitis 启动](../../README.md#e4-vitis-debug) |
| 实录复盘 | [003 / 004 与首故障 17](../../verification/experiment/e4/review116/REPLAY.md) · [三相零偏与 CH5 来源](../../verification/studio/ch5_recovery.md) |
| 模型及控制 | [1.179 与轨迹、减速余量](../../verification/experiment/e4/review116/MODEL.md) · [IRQ、退出、两核、速度保护和 PTP](../../verification/experiment/e4/review116/CONTROL.md) · [实时接口](../../integration/ps_pl/AX04B_INTERFACE.md) |
| 位置和波形 | [预览、实际采用、实录回看、双游标、图例和导出](../../verification/experiment/e4/review116/SCOPE.md) |
| 组装与验证 | [Qt 同轮操作、留窗与打包](../../verification/experiment/e4/review116/README.md) · [硬件输入与时序](../../verification/experiment/e4/review116/PL.md) · [d6/app17 清单](../../verification/experiment/e4/review116/r1/manifest.json) · [d5/app16 清单](../../verification/experiment/e4/review115/manifest.json) |

后续实机需独立核实对齐偏置与两方向响应、正常退级、实际触点和母线、共同偏移、两端减速和失能滑行余量。复核前保留运行上限默认值 20 mm/s，按设备与现场条件选更低给定。100 mm/s 是独立软件保护检测值。
