# AXU5EV · 双核与 PL 永磁直线电机研究平台

**[PR #113 · Studio 记录名称与 CH5 三点恢复](verification/studio/ch5_recovery.md)**　Draft 待审。沿用 [d4/app11 配套](verification/experiment/e4/review111c/README.md)。三相和 100 mA 仅在每次零偏 1024 点结果验收时判断一次，之后所有阶段只显示与记录。[app7 现场记录](verification/experiment/e4/e4_3a_app7_field.md)两次旧码 20 的同帧三相和均缺失。app11 复用 d4，修复 CH5 重入时报码 10 和零偏附近错帧清除配置的问题。**仅在独立标定中，由操作者现场核实预充后点一次「请求继电器吸合」。释放时单侧 P3 不足以确认预充。实机三点已采并获人工接受，CH5 未下发、未回读，功率未放行。**[Vitis 一键 Debug](#e4-vitis-debug) · [当前进度](coordination/HANDOFF.md)。

[交付索引](coordination/tasks/e4_2_preparation.md) · [状态与参数](verification/experiment/e4/review13/control.md) · [配套与验证](verification/experiment/e4/review111c/README.md) · [操作卡](verification/experiment/e4/E4_2_ZH.md) · [Studio](docs/MOTOR_CONTROL_STUDIO_ZH.md) · [白盒](docs/AXU5EV_EXPERIMENT_WHITEBOX_ZH.md)

## E4 Vitis Debug

**首选一键 Debug**　另获现场许可后，打开 app11 并核对配置 → Debug → 先运行 R5F_0，再运行 A53_0 → 连接 Studio。交接页和操作卡中提到的手动下载 PL 仅作备用。

适用于 AXU5EVB-E、Vitis Unified IDE 2026.1、JTAG 启动和 [d4/app11 配套文件](verification/experiment/e4/review111c/manifest.json)。E4-2 下载期间只给控制板上电，驱动板 24 V 先关，48 V 母线和电机动力线物理断开。Vitis 工作区为 `D:/Project/AXU5EV/.runtime/e4/d4/app11`，沿用配套构建，无需重新 Build。

### 一键 Debug 与双核运行

1. 在 **FLOW → network** 选择已配置自动下载的启动项（首次使用见[下方设置](#首次设置一键-debug)），只点一次 **Debug**。Vitis 会下载 PL 位流、运行 FSBL 并加载两份 ELF。无需另点 **Vitis → Program Device**，也不用再为 `control` 启动 Debug。
2. 下载和初始化无报错、双核停在[应用入口](verification/experiment/e4/review111c/README.md)后，即使当前高亮的是 A53，也先选 **Cortex-R5 #0**（`control.elf`）点 **Continue**。若停在 `main`，在该核再点一次 **Continue**。
3. 等 R5F_0 显示 **Running**，再选 **Cortex-A53 #0**（`network.elf`）点 **Continue**。若停在 `main`，在该核再点一次 **Continue**。
4. 两核均为 **Running** 后，从桌面打开 **Motor Control Studio**，单客户端连接 GEM3。按[无母线操作卡](verification/experiment/e4/E4_2_ZH.md#桌面连接与记录)核对设备与停机状态，开始记录并接续 24 V 辅助上电流程。

两核分别继续，不点全部继续。若停在 `_exit`、异常断点或反复命中同一断点，先看 Debug Console。

### 首次设置一键 Debug

app11 在 **FLOW → network → Debug → Open Settings** 提供 `MBDL4_E4_Unified_Auto` 和备用的 `MBDL4_E4_Unified_Manual`。Auto 打开 Program Device，Manual 关闭。首次使用核对下表。设备选择取自本地 app7 一键项，本次未枚举板卡。保留原 app7、app9、app10 及各自的启动配置，回退时按[工作区指南](docs/WORKSPACE_GUIDE_ZH.md)整套切换。

| 启动项设置 | 取值 |
|---|---|
| Target Connection / Target Setup Mode | `Local` / Baremetal Debug |
| Device → Select | 取消 Auto Detect，选择现场的 Digilent JTAG-HS1 和同板的 PL、PS。原配置 PL 为 `2-xczu5`，换板或换线后按实际枚举选择 |
| Bitstream File | `app11/network/_ide/bitstream/ax04b_an706.bit`，与 d4 硬件清单内 BIT 一致 |
| **[Program Device](https://docs.amd.com/r/2026.1-English/ug1400-vitis-embedded/Main-Page?contentId=OkRrtLaJgJ9Y4Q8V7FV90A)** | **勾选**，让 Debug 自动下载上述位流。Partial Bitstream、Skip Revision Check 均不勾选 |
| 初始化 | 勾选 Reset Entire System、Enable RPU Split Mode、Init With FSBL。Reset APU、Reset RPU 不勾选 |
| Board Initialization | FSBL，沿用 `.runtime/e4/d4/platform/dual/export/dual/sw/boot/fsbl.elf`，退出符号 `XFsbl_Exit` |
| R5F_0 | `psu_cortexr5_0` → `app11/control/build/control.elf`，Reset Processor、Stop At Entry 均勾选 |
| A53_0 | `psu_cortexa53_0` → `app11/network/build/network.elf`，Reset Processor、Stop At Entry 均勾选 |

**预期顺序**　系统复位 → 配置 PL → FSBL 初始化及交接 → 加载双核 ELF。[AMD 2026.1 的 JTAG 分支](https://github.com/Xilinx/embeddedsw/blob/b5cd5477bb44b9fadd98be10ea2f12705b9287f3/lib/sw_apps/zynqmp_fsbl/src/xfsbl_handoff.c#L784-L793)在交接时检测到 `PL_DONE` 后，依次解除 PS–PL 隔离、释放 PL 复位。正常启动无需手动执行 Tcl 或读取隔离寄存器。保留两核的 Stop At Entry，由操作者决定何时继续运行。

<details>
<summary>备用 · 单独下载 PL，再用关闭自动下载的启动项运行双核</summary>

沿用此前多次使用的手动流程。若从一键模式切换，先结束已打开的调试会话。

1. 打开 **Vitis → Program Device**，选项目 `network`、连接 `Local`。点 **Device → Select**，[取消 Auto Detect 并手选器件](https://docs.amd.com/r/2026.1-English/ug1400-vitis-embedded/Multi-Cable-and-Multi-Device-Support?contentId=TpY54qTgxBf_0P5ZsC1O5g)。旧记录选 Digilent JTAG-HS1 和 PL `2-xczu5`（IDCODE `04720093`），再点 **Select**。
2. **Bitstream/PDI** 选同一份 `.runtime/e4/d4/hardware/ax04b_an706.bit`。Partial Bitstream、Skip Revision Check 均不勾选。点 **Program**，Output 出现 `FPGA configuration complete.` 表示位流下载成功。
3. 回到 **FLOW → network**，先核实备用项 **Program Device 不勾选**，避免重复下载，再启动一次 Debug。双核加载正常后，按上文顺序先继续 R5F_0，再继续 A53_0。

2026-12-27 现场记录中，Local 测试成功，自动选取时报 `Connection not found with name`，手选后下载成功。原手动项启用了 Reset Entire System。[系统复位可能清除 PL 配置](https://docs.amd.com/r/en-US/ug1085-zynq-ultrascale-trm/PL-Clearing)，FSBL 能否自动处理隔离和复位取决于交接时的 `PL_DONE`。若复位清掉位流，优先改用上面的一键 Debug。

</details>

<details>
<summary>仅供旧顺序排障 · FSBL 已运行、随后才加载 PL</summary>

若 FSBL 交接时 PL 尚未配置，FSBL 会跳过隔离解除和复位释放。保持两核暂停，完成 PL 配置后，在同一个 Vitis XSDB Console 选择 `Cortex-A53 #0` 作为访问目标，加载本次平台 `.runtime/e4/d4/platform/dual/` 下配套的 `psu_init.tcl`。把第二行花括号内的文字换成该文件的实际完整路径（用正斜杠）。逐行执行，报错即停。

```tcl
targets -set -filter {name =~ "Cortex-A53 #0"}
source {本次平台的 psu_init.tcl 完整路径}
psu_ps_pl_isolation_removal
psu_ps_pl_reset_config
```

只调用上述两个过程，不执行完整 `psu_init`，不重复初始化 DDR。不要照搬[旧 AX02C 顺序](firmware/r5/ax02c/FIRST_BOARD_RUN_ZH.md#L52-L75)中的平台路径。若初始化或下载报错，保留出错日志，先处理该错误。

</details>

<details>
<summary>交付记录与离线复核</summary>

[app6 一键启动与双核运行已实测](verification/experiment/e4/review109/field.md)。app11 仅离线核对，[ELF 入口](verification/experiment/e4/review111c/README.md)为 R5F_0 `0x3C`、A53_0 `0x10000000`。

编辑或复制配置会改变工作区的 `launch.json`。[原离线脚本](scripts/check_a53_ro.py#L91-L98)检查两个启动项及其配套路径，[原清单](verification/experiment/e4/review111c/manifest.json)也记录了该文件的哈希。仅在复核原交付包时使用留存的原始文件。日常 Debug 无需运行离线脚本。

</details>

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
| 使用已配套工程 | [Vitis Debug](#e4-vitis-debug) · [配套清单](verification/experiment/e4/review111c/manifest.json) | `.runtime/e4/d4/app11`，首次须核实一键配置，备用为原手动项 `MBDL4_E4_Unified_Manual`。启动资格与现场授权分开核实。 |

## 阶段与证据

| 范围 | 可复查结果 | 验收边界 |
|---|---|---|
| 纯仿真与标定准备 | [AQM 初始参数研究](verification/experiment/issue80/README.md) · [AN706 原码](verification/experiment/an706_board_feedback/20261208/README.md) · [三相](verification/experiment/an706_board_feedback/20261209/nominal/README.md) · [QEP](verification/experiment/an706_board_feedback/20261209/qep/Q8_and_summary.md) | 分项、分版本证据。实际电流增益、机械尺度与电磁相位仍需独立依据。 |
| E1–E3 | [双核只读现场](verification/experiment/pr99/e1_20261221/README.md) · [E2 命令链](coordination/reports/e2_dual_control.md) · [E3 整口现场](https://github.com/kazecode666/AXU5EV/pull/106) | 保留原结论。E3 的独立短脉冲工程不用于 E4-2。 |
| E4-1 → E4-2 历史版本 | [app2 基线](verification/experiment/e4/review1/README.md) · [app3 准备](verification/experiment/e4/app3/README.md) | app2 禁用复位且配置要求 CH5。app3 允许受限复位并默认只启用 CH1–3 换算。整套回退，禁止混装。 |
| 后续 | [任务书第 8 节](https://github.com/kazecode666/AXU5EV/pull/108) · [双轴底板 #101](https://github.com/kazecode666/AXU5EV/pull/101) | E4-2 现场及此后的功率标定、对齐和运动分段评审。双轴底板独立推进。 |

[生成源](generated/experiment) · [专项测试](simulation/tests) · [验证目录](verification) · [报告](coordination/reports) · [历史事项与分支建议](coordination/reports/e4_2_history.md) · [历史模型来源](references/legacy) · [协作规则](AGENTS.md)
