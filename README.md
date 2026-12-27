# AXU5EV · 双核与 PL 永磁直线电机研究平台

**[#108 统一工程已合并](https://github.com/kazecode666/AXU5EV/pull/108)，E4-2 正在进行无母线验证。** 使用 d3/app6。[Vitis 下载与双核启动](#e4-vitis-debug) · [当前进度](coordination/HANDOFF.md)。保护初值已配置，功率操作未放行。

[交付索引](coordination/tasks/e4_2_preparation.md) · [状态与参数](verification/experiment/e4/review13/control.md) · [配套与验证](verification/experiment/e4/review14/README.md) · [操作卡](verification/experiment/e4/E4_2_ZH.md) · [Studio](docs/MOTOR_CONTROL_STUDIO_ZH.md) · [白盒](docs/AXU5EV_EXPERIMENT_WHITEBOX_ZH.md)

## E4 Vitis Debug

**d3/app6 启动顺序**　手选 PL 并下载 BIT → 一次双核 Debug（FSBL 处理 PS–PL 隔离和复位）→ R5F_0 → A53_0 → Studio。

适用于 AXU5EVB-E、Vitis Unified IDE 2026.1、JTAG 启动及[本套构建清单](verification/experiment/e4/review14/manifest.json)。由操作者执行。E4-2 下载期间只给控制板上电，驱动板 24 V 先关，48 V 母线和电机动力线物理断开。从仓库根目录打开已构建的 `.runtime/e4/d3/app6` 工作区，无需重新 Build。下文的 `d3/` 指 `.runtime/e4/d3/`，`app6/` 指该工作区。

### 1. 单独下载 PL

1. 打开 **Vitis → Program Device**，选项目 `network`、连接 `Local`。点 **Device → Select**，取消 **Auto Detect**，手选本机的 `Digilent JTAG-HS1` 和对应的 PL（本次为 `2-xczu5`，IDCODE `04720093`），再点 **Select**。换线或换板后按实际枚举选择。
2. **Bitstream/PDI** 选 `.runtime/e4/d3/hardware/ax04b_an706.bit`。`Partial Bitstream`、`Skip Revision Check` 均不勾选。点 **Program**，在本次任务的 Output 中看到 `FPGA configuration complete.` 即可。

2026-12-27 现场记录中，`Local` 连接测试成功，自动选择时报 `Connection not found with name`。手动选择后，日志依次出现 `targets -set -filter`、指向 d3 的 `fpga -file` 和配置成功消息。沿用这个[手选器件方法](https://docs.amd.com/r/2026.1-English/ug1400-vitis-embedded/Multi-Cable-and-Multi-Device-Support)，保留原连接。仅在 **Program Device** 窗口手选，下一步的 Debug 配置保持原样。

### 2. 一次 Debug 加载两个应用

在左下 **FLOW** 选 `network`，点 **Debug**，使用已有的 `MBDL4_E4_Unified_Manual` 启动一次。该[启动项](verification/experiment/e4/review14/package.json#L27-L96)已包含以下配置，保留原值。不要再为 `control` 单独启动第二次 Debug。

| 项目 | app6 设置 |
|---|---|
| Target | `Local`，Baremetal Debug，Device 保留 Auto Detect，Program Device 不勾选 |
| 初始化 | 勾选 Reset Entire System、Enable RPU Split Mode、Init With FSBL。Reset APU / Reset RPU 不勾选 |
| A53 初始化程序 | `d3/platform/dual/export/dual/sw/boot/fsbl.elf`，退出符号 `XFsbl_Exit` |
| R5F_0 | `psu_cortexr5_0` → `app6/control/build/control.elf`，Reset Processor、Stop At Entry 均勾选 |
| A53_0 | `psu_cortexa53_0` → `app6/network/build/network.elf`，Reset Processor、Stop At Entry 均勾选 |

**谁解除 PS–PL 隔离、释放 PL 复位？** 标准顺序由 FSBL 处理。[AMD 2026.1 的 JTAG 分支](https://github.com/Xilinx/embeddedsw/blob/b5cd5477bb44b9fadd98be10ea2f12705b9287f3/lib/sw_apps/zynqmp_fsbl/src/xfsbl_handoff.c#L784-L793)在 `XFsbl_PLCheckForDone()` 成功时依次调用 `psu_ps_pl_isolation_removal_data()` 和 `psu_ps_pl_reset_config_data()`。按上述顺序启动时，直接进入第 3 步，无需手动执行 Tcl 或读取隔离寄存器。单独的 Program 成功消息只说明位流配置成功。

<details>
<summary>仅当先运行 FSBL、后加载 PL 时，如何补做隔离与复位</summary>

若 FSBL 交接时 PL 尚未配置，以上分支会跳过。保持两核暂停，完成 PL 配置后，在同一个 Vitis XSDB Console 选择 `Cortex-A53 #0` 作为访问目标，加载本次平台 `.runtime/e4/d3/platform/dual/` 下配套的 `psu_init.tcl`。把第二行花括号内的文字换成该文件的实际完整路径（用正斜杠）。逐行执行，报错即停。

```tcl
targets -set -filter {name =~ "Cortex-A53 #0"}
source {本次平台的 psu_init.tcl 完整路径}
psu_ps_pl_isolation_removal
psu_ps_pl_reset_config
```

只调用上述两个过程，不执行完整 `psu_init`，不重复初始化 DDR。不要照搬[旧 AX02C 顺序](firmware/r5/ax02c/FIRST_BOARD_RUN_ZH.md#L52-L75)中的平台路径。若初始化或下载报错，保留出错日志，先处理该错误。

</details>

### 3. 先运行 R5F_0，再运行 A53_0

1. 等两个应用加载后停在入口（[本版 ELF 入口](verification/experiment/e4/review14/check.txt)为 R5F_0 `0x3C`、A53_0 `0x10000000`）。即使当前高亮的是 A53，也先选 **Cortex-R5 #0**（`control.elf`），点 **Continue**。若停在该核预设的 `main` 断点，再点一次 **Continue**。等 R5F_0 显示 **Running**。
2. 再选 **Cortex-A53 #0**（`network.elf`），点 **Continue**。若停在 `main`，再点一次 **Continue**。两核均为 **Running** 后再连接 Studio。不要点全部继续，也不要启动其他核。若停在 `_exit`、异常断点或反复命中同一断点，先看 Debug Console。
3. 从桌面打开 **Motor Control Studio**，单客户端连接 GEM3。在 **设备状态 → 设备概览 → 系统信息** 核对 `mbdl4-e4-unified-2`、App `0x45344105`、PL `0x45345003`，以及两核提交均与清单的 `c919ccd6…` 一致。采样持续更新、STOP、未 ARM、CTRL_EN 和 PWM_EN 均关后，接续[无母线操作卡](verification/experiment/e4/E4_2_ZH.md#桌面连接与记录)开始记录和 24 V 辅助上电流程。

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
    PL -.->|"分级联锁，现场未放行"| D["MBDL4 · AQM30-B2 并联"]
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
| 使用已配套工程 | [Vitis Debug](#e4-vitis-debug) · [配套清单](verification/experiment/e4/review14/manifest.json) | `.runtime/e4/d3`，应用 `app6`，手动项 `MBDL4_E4_Unified_Manual`。启动资格与现场授权分开核实。 |

## 阶段与证据

| 范围 | 可复查结果 | 验收边界 |
|---|---|---|
| 纯仿真与标定准备 | [AQM 初始参数研究](verification/experiment/issue80/README.md) · [AN706 原码](verification/experiment/an706_board_feedback/20261208/README.md) · [三相](verification/experiment/an706_board_feedback/20261209/nominal/README.md) · [QEP](verification/experiment/an706_board_feedback/20261209/qep/Q8_and_summary.md) | 分项、分版本证据。实际电流增益、机械尺度与电磁相位仍需独立依据。 |
| E1–E3 | [双核只读现场](verification/experiment/pr99/e1_20261221/README.md) · [E2 命令链](coordination/reports/e2_dual_control.md) · [E3 整口现场](https://github.com/kazecode666/AXU5EV/pull/106) | 保留原结论。E3 的独立短脉冲工程不用于 E4-2。 |
| E4-1 → E4-2 历史版本 | [app2 基线](verification/experiment/e4/review1/README.md) · [app3 准备](verification/experiment/e4/app3/README.md) | app2 禁用复位且配置要求 CH5。app3 允许受限复位并默认只启用 CH1–3 换算。整套回退，禁止混装。 |
| 后续 | [任务书第 8 节](https://github.com/kazecode666/AXU5EV/pull/108) · [双轴底板 #101](https://github.com/kazecode666/AXU5EV/pull/101) | E4-2 现场及此后的功率标定、对齐和运动分段评审。双轴底板独立推进。 |

[生成源](generated/experiment) · [专项测试](simulation/tests) · [验证目录](verification) · [报告](coordination/reports) · [历史事项与分支建议](coordination/reports/e4_2_history.md) · [历史模型来源](references/legacy) · [协作规则](AGENTS.md)
