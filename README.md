# AXU5EV · 双核与 PL 永磁直线电机研究平台

**当前阶段为 [E4-2 实机前准备 · Draft #108](https://github.com/kazecode666/AXU5EV/pull/108)。** [#107](https://github.com/kazecode666/AXU5EV/pull/107) 已合并。新版 `app3` 用于无母线、禁驱动的反馈检查，支持人工单次 F_Reset、三相独立零偏和 CH5 原码记录。功率包未生成，E4-2 现场验收为 `NOT_RUN`。复审前不连板、不上电。

[当前交接](coordination/HANDOFF.md) · [本轮交付与验证](coordination/tasks/e4_2_preparation.md) · [现场操作卡](verification/experiment/e4/E4_2_ZH.md) · [Studio 使用说明](docs/MOTOR_CONTROL_STUDIO_ZH.md) · [当前界面与离线验证](verification/experiment/e4/app3/ui/README.md) · [工程白盒说明](docs/AXU5EV_EXPERIMENT_WHITEBOX_ZH.md)

## 系统架构

```mermaid
flowchart LR
    PC["Motor Control Studio 3<br/>人工确认 · 记录 · STOP"] <-->|"GEM3 / TCP"| A["A53_0<br/>单连接 · 命令与回读"]
    A <-->|"共享内存邮箱"| R["R5F_0<br/>10 kHz IRQ · 状态机<br/>速度 1 kHz · 位置 100 Hz"]
    R -->|"下一帧参考 · 许可 · STOP"| PL["PL<br/>采样 · FOC · SVPWM<br/>电流与 PWM 10 kHz"]
    PL -->|"冻结帧 · IRQ · 采用回执"| R
    ADC["J15 · AN706 / AD7606<br/>三相电流 · Idc · CH5"] --> PL
    J["J16 · 接口板<br/>ABI-51X · ERRI / ERRU"] --> PL
    PL -->|"共享缓冲 · 人工 F_Reset"| J
    PL -.->|"app3 禁止吸合、使能与 PWM"| D["MBDL4 · AQM30-B2 并联"]
```

- [AXU5EVB-E](hardware/axu5ev/ALINX_BOARD_FACTS.md) 上的 PL 处理同步采样、电角度、定点电流环和快速联锁。[J15 采样板](hardware/axu5ev/an706/README.md)与 J16 接口板走不同信号链。CTRL_EN 同时影响输出和故障反馈缓冲，关闭时不能判断两路故障电平。
- [A53_0 网络服务](firmware/a53_ro/network.c)转交请求，[R5F_0 固件](firmware/r5/motor_control/ax04b/e4_control.h)逐帧核对条件。板内回执、真实引脚、驱动器灯态及触点须分别记录。完整接口见 [PS–PL 合同](integration/ps_pl/AX04B_INTERFACE.md)。
- 开发环境为 Windows、MATLAB/Simulink R2026b、Embedded Coder、HDL Coder、Vivado/Vitis 2026.1、Python 与 Qt。板级产物与厂商工具链留在[本机工作区](docs/WORKSPACE_GUIDE_ZH.md)，仓库保留源码和精简证据。

## 按目的选择入口

| 任务 | 从哪里开始 | 输入、结果及写入范围 |
|---|---|---|
| 查看和仿真 | [纯仿真](simulation/START_SIMULATION.m) 或 [实机分区](simulation/START_EXPERIMENT.m) | Hybrid 默认 AUM3。实机查看打开 R5 模型和实验 PL 总模型。两者按各自参数初始化，不调用正式生成器。[运行说明](simulation/README_运行说明.md) |
| 重新生成算法 | [generate_motor.m](simulation/MotorControl/generate_motor.m) | 读取实机参数，**保存 R5 源模型和 Motor_PL 两份 SLX**，向全新目录导出 C、FOC HDL 和参数。只查资料时不运行。 |
| 离线构建 E4 | [构建说明](simulation/MotorControl/README.md) | 核对冻结 T06 FOC、E4 模型 1.175 的 ERT、手写两核固件和 PL 联锁。按改动范围选用同套硬件平台，在新目录构建和核对两个 ELF。 |
| 使用已配套工程 | [app3 证据与清单](verification/experiment/e4/app3/README.md) | 交付根 `D:/Project/AXU5EV/.runtime/e4/d1`，应用 `app3`，手动启动项 `MBDL4_E4_2_Manual`。经另行授权后按操作卡进入桌面 Studio，保存当次记录。 |

## 阶段与证据

| 范围 | 可复查结果 | 验收边界 |
|---|---|---|
| 纯仿真与标定准备 | [AQM 初始参数研究](verification/experiment/issue80/README.md) · [AN706 原码](verification/experiment/an706_board_feedback/20261208/README.md) · [三相](verification/experiment/an706_board_feedback/20261209/nominal/README.md) · [QEP](verification/experiment/an706_board_feedback/20261209/qep/Q8_and_summary.md) | 分项、分版本证据。实际电流增益、机械尺度与电磁相位仍需独立依据。 |
| E1–E3 | [双核只读现场](verification/experiment/pr99/e1_20261221/README.md) · [E2 命令链](coordination/reports/e2_dual_control.md) · [E3 整口现场](https://github.com/kazecode666/AXU5EV/pull/106) | 保留原结论。E3 的独立短脉冲工程不用于 E4-2。 |
| E4-1 → E4-2 | [app2 基线](verification/experiment/e4/review1/README.md) · [app3 准备](verification/experiment/e4/app3/README.md) | app2 禁用复位且配置要求 CH5。app3 允许受限复位并默认只启用 CH1–3 换算。整套回退，禁止混装。 |
| 后续 | [任务书第 8 节](https://github.com/kazecode666/AXU5EV/pull/108) · [双轴底板 #101](https://github.com/kazecode666/AXU5EV/pull/101) | E4-2 现场及此后的功率标定、对齐和运动分段评审。双轴底板独立推进。 |

[生成源](generated/experiment) · [专项测试](simulation/tests) · [验证目录](verification) · [报告](coordination/reports) · [历史事项与分支建议](coordination/reports/e4_2_history.md) · [历史模型来源](references/legacy) · [协作规则](AGENTS.md)
