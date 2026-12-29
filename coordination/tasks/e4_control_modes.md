# E4-4B · 控制模式与 Motor Control Studio

[kazecode666/AXU5EV #115 任务书](https://github.com/kazecode666/AXU5EV/pull/115) · [首次对齐基线 #114](https://github.com/kazecode666/AXU5EV/pull/114) · [交接](../HANDOFF.md) · [Studio](../../docs/MOTOR_CONTROL_STUDIO_ZH.md) · [实时接口](../../integration/ps_pl/AX04B_INTERFACE.md)

**Draft 待人工审查**　`codex/e4-polarity-control-modes`，t11 工作树。基线 `4601fd70a9f70904b407c3364c9e6c8f7092fe2d`。本机配套根 `D:/Project/AXU5EV/.runtime/e4/d5`，Vitis 2026.1 工作区 `app16`。双核代码 `2503e940db4b74a96966135b581ac57afabb230a`，桌面入口使用 t11 的代码和同版参数。见[目录及 d4/app15 整套回退](../../docs/WORKSPACE_GUIDE_ZH.md)。

| 复核项 | 直接入口 |
|---|---|
| 限值、操作步骤、B2 参数核对 | [操作卡](../../verification/experiment/e4/review115/CARD.md) |
| 界面及操作证据 | [五模式与未采用提示](../../verification/experiment/e4/review115/ui/README.md) · [窄窗口](../../verification/experiment/e4/review115/ui/narrow.png) |
| 方向、原码、CH5、FOC、死区、PL 保护 | [XSim 与实现报告](../../verification/experiment/e4/review115/pl/README.md) · [参数源](../../simulation/MotorControl/init_params.m) |
| 采用与反馈 | [61 个中断用例、双核连续回环、位置拒绝边界](../../verification/experiment/e4/review115/CONTROL.md) |
| 记录 | [连续窗口](../../verification/experiment/e4/review115/ui/history.png) · [提前保护](../../verification/experiment/e4/review115/ui/fault.png) · [故障拍回看](../../verification/experiment/e4/review115/ui/fault-history.png) |
| 构建与版本 | [核对结果和回退校验](../../verification/experiment/e4/review115/README.md) · [配套文件清单](../../verification/experiment/e4/review115/manifest.json) |

实机通讯、JTAG、通电、实际 PWM、现场增益回读、运动响应及闭环稳定性均为 `NOT_RUN`。本轮保留 #114 的现场记录与原三点，未把软件模拟等同于实测。
