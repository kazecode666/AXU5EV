# d5 硬件接口与验证

[kazecode666/AXU5EV #115](https://github.com/kazecode666/AXU5EV/pull/115) · [实时接口](../../../../../integration/ps_pl/AX04B_INTERFACE.md) · [交付索引](../../../../../coordination/tasks/e4_control_modes.md)

## 实机接口

生产 RTL 为 `4636aa56769f2e58bdc0c4f0aad27288a48ac32e`，PL 身份 `0x45345005`，参数标识 `1120944208`。[参数入口](../../../../../scripts/e4_params.py)与 [d5 导出](../../../../../scripts/motor_control_studio/e4_motor.json)的指纹为 `160c997c53cd8f60104f814f7cdc65dc1dc892d6533516b89693e9e629d9f999`。旧 d4 参数、实时代码与 PL 不得混用。

- [AN706 观察器](../../../../../hardware/axu5ev/motor_control/rtl/top/ax03c_an706_observer.sv)按 CH1、CH2、CH3 接 A、B、C。唯一的符号变换来自每路 `G24=-58182`。[T10](../../../issue91/an706_candidate_sources.list) 保留原始 16 位有符号码，原码按符号扩至 33 位、左移 16 位、减去 B16，再乘 32 位有符号 G24。65 位乘积在有效范围内保留有符号 64 位，右移 16 位并就近取偶。反馈、单相门限、三相和、FOC 与记录共享结果。CH4、CH5、QEP、换相偏置不变。
- [实时报文](../../../../../hardware/axu5ev/motor_control/rtl/axi/ax04b_realtime_axi.sv)仍按 8 字整体提交。偏移 `0xb8` 的 bit10 选择固定试验角，同时要求 bit0 固定、bit1 PWM。字 4/5 此时是归一到 [0, 2π) 的 Q32 电角度，角速度为 0。原对齐固定角保持 0，编码器模式仍按位置和偏置计算。bit9 标记电压，要求同时置 bit10 与 bit2 清 PI。字 0/1 此时是有符号 Q24 电压，其余模式是有符号 Q24 电流。未取得许可不能借该标记输出。
- [新接线](../../../../../hardware/axu5ev/motor_control/rtl/control/e4_foc_connections.sv)使用封存的 T06 生成子模块和使能时序。电压给定直接按位扩展到 Q40，接入原矢量限幅器的输入，电流 PI 两轴的参考为 0 且积分清零。保留同帧实测 Udc、逆 Park、SVPWM、Q30 占空比端口取偶、比较值映射、互补、死区及门控。电压每轴 ±0.5 V，最大矢量约 0.7071 V。以模型 Rs=1.45 Ω 估算近静止直流矢量约 0.488 A，实际电流须看反馈。原矢量限幅约为 `0.9 × Udc / √3`，最低合格母线 12 V 时约 6.24 V。独立单相绝对峰值达到 1.5 Apeak 即封锁。电流参考仍为 d 轴 ±0.5 Apeak，q 轴 ±1.2 Apeak。
- [帧调度](../../../../../hardware/axu5ev/motor_control/rtl/control/motor_foc_control.sv)保留 P351 冻结、P667 结果、P2500 谷值采用与 P2509 诊断发布。诊断字 41 bit8 表示该计算使用电压输入，字 49/50 对应 Q24 V 或 A。只有同槽有效计算和 PWM 回执才能证明逻辑采用。实际端电压、触点和电机响应仍须现场另验。

## 高速观测与首因

[512 槽只读缓存](../../../../../hardware/axu5ev/motor_control/rtl/axi/e4_history_axi.sv)覆盖 51.2 ms 标称时长，为 PS 留出回读余量。对外短窗仍然是单次 256 点。每次发布时独立写入完整的 82 个诊断字、序列号、epoch 与标记，控制路径不等待 AXI 读。对观察器基址 `0x80000000` 的读取遵循下表。

| 读取偏移 | 含义 |
|---|---|
| `0x000` | 冻结最新已发布槽并返回序列号。恰逢发布沿时看到前一槽。 |
| `0x800 + (sample_id & 0x7fc)` | 按目标采样号冻结历史槽并返回其序列号。每帧采样号加 500，索引加 125，与 512 互质。 |
| `0x004 / 0x008` | 读冻结 epoch 和标记。标记 bit0 仅表示写过该槽。未写过时返回 0。 |
| `0x00c + 4 × n` | 冻结诊断字。比对完整采样号和 64 位 tick，避免将被覆盖的新帧当作旧帧。读末字 81 后释放，新的 BEGIN 可直接替换已冻结槽。 |

独立 PL 锁存与上述历史读口分开。当前帧先执行快速封锁。相别在锁存三相值后按全宽绝对值比较，同幅取 A、B、C 中靠前者。无效样本不推测相别。STOP、撤权与后续转换保持原首因，合格的显式 CLEAR 或硬件复位才清除。实时端点 `0x80002000` 保留下列首因字段。

| 读取偏移 | 含义 |
|---|---|
| `0x6c / 0x70 / 0x74 / 0x78` | Q24 门限 25165824、首因 1 单相越限或 2 采样无效、首因采样号、旧 27 位饱和绝对峰值。 |
| `0xdc` | bit1:0 为 A=1、B=2、C=3、无效=0。bit8–10 为 A/B/C 换算有效，bit11 为 Udc 有效，bit12 为原码有效。 |
| `0xe0 / 0xe4 / 0xe8 / 0xec` | 带符号故障相电流与三相 Q24 A。峰值超过旧 27 位范围时可据 0xe0 核对。 |
| `0xf0 / 0xf4 / 0xf8 / 0xfc` | CH1/2、3/4、5/6 各一字，低位是序号较小的一路。末字为 Udc Q24 V。仅解释有效数据。 |

## 定向验证

[XSim 联合测试台](../../rtl/e4_control_tb.sv)使用 AD7606 数字模型和 AXI 测试主机。零偏先取一个合格同步样本，随后仅在禁用输出时向原累加器回放 1023 次该输入，须实际通过 1024 点累计与提交。校准时长不由这次加速仿真证明。速度和位置外环由 R5F 生成控制程序验证，RTL 检查相应的电流参考、角度、PWM 和退出序列。实板、JTAG、实际 PWM 及电机闭环稳定性均为 `NOT_RUN`。

[联合结果摘录](xsim.txt)来自 Vivado Simulator 2026.1，生产源码与测试台使用同一个 [清单](../../../../../hardware/axu5ev/motor_control/sources.list)。历史缓存另用[独立激励](../../rtl/e4_history_tb.sv)加速覆盖完整地址空间。

| 定向项目 | 检查内容 |
|---|---|
| 极性与幅值 | 各相分别注入 −64、0、+64 count，输出 +3723648、0、−3723648 Q24，其余相不变。各路附加正负偏置、符号扩展、±0.25 和 ±0.75 count 半值取偶检查。 |
| 单相保护 | Q24 25165824 的正负上下一个 LSB 及等值，三路共 18 个边界。实际 ADC 数字链注入 C 相 −433、+433 count 分别观察到 +25192806、−25192806 Q24。P275 收到测量，P276 封锁，P300 通过 MMIO 检查首因与原码，STOP 后保留。故障相无效时不补相别。 |
| 固定角电流 | 零反馈下给定 +0.5、−1.2 Apeak，限幅前电压 Q20 为 +30932992、−74239181，限幅后 +10059504、−24142811。交换正负再归零，验证给定采用与角度切换。 |
| 闭环对照 | 用相同的冻结输入并行调用未修改的原始 `AX04_FOC_FOC_DUT`，32 个有效闭环帧的三路占空比和 6 个原始全宽 dq 观察口逐位一致。样本覆盖对齐、带编码器的电流参考和固定角电流参考。 |
| 电压开环 | 两轴分别 ±0.5 V、归零、0 与 π/2 电角度、两种同槽 Udc。依据线电压差消除 SVPWM 共模量，核对预期逆变换与实际 Q30 占空比的对应，误差小于 0.1 mV。仅验证数字指令。在 d 轴 +0.5 V 时将三相原码由 0 改成 200、−60、−20，三相和约 −416 mA，dq 电流有变化，三路占空比保持 545085574、528656258、528656258。超过正负限值一位、缺 PI 清零位或缺固定角标志均被拒绝。 |
| 母线标定 | 使用本机 P3 的 G24=57638、B16=16013616，注入 14512 count，Udc 回读 822358904 Q24，三相校准版本、零偏与累计点数 1024 保持。 |
| 互锁和截止 | 先保持继电器、驱动与 PWM 分级，再按 7→3→1→0 回退。独立继电器、ERRI、ERRU、缺包、下电顺序、首谷值、100 个 PWM 时钟死区。另测 2 次排队中与 2 次采用后、首 PWM 前取消，启动脉冲为 0。P4984 接收，P4985 拒绝。 |
| 历史 | 512 槽 × 82 字逐一核对，覆盖采样号回绕、冻结期间覆盖原槽、AXI 读端停顿、重新读新槽和复位后的空槽。 |

用例源码为 `59a8b7785d913be5baecb30f1574dd0aef380a92`。t11 的 `.runtime/e4/review115/pl/` 保留各次记录，最终结果为 modes3 和 cancel3。初次扩展用例 modes1 使用了 XSim 不支持的 `$abs`，更换为测试台实数绝对值函数。modes2 的旧母线检查按零偏置计算，在非零 B16 的 P3 首帧失败。改为按实际 G24、B16 和就近取偶独立计算，并保留已知输入的固定期望值。两次均未改动生产设计。

测试重放时在 t11 的 PowerShell 选择尚未使用的目录，避免覆盖既有证据。

```powershell
$p = 'D:/Project/AXU5EV/.runtime/e4/d5/package'
$env:MC_AN706_PREPROCESS_LIST = (Resolve-Path verification/experiment/issue91/an706_candidate_sources.list).Path
$env:MC_FOC_DIR = (Resolve-Path "$p/hdl/AXU5EV_Experiment_FOC").Path
$m = Get-Content "$p/motor.json" -Raw | ConvertFrom-Json
$env:MC_ID = $m.values.id_q24
$env:MC_IQ = $m.values.iq_q24
$env:MC_HASH = $m.pl_hash
$env:E4_I_TRIP_Q24 = $m.values.trip_q24
$env:E4_U_Q24 = $m.values.u_q24
./scripts/motor_control_run_rtl.ps1 -Suite an706-e4 -E4ZeroReplay -RunDir .runtime/e4/review115/pl/replay_modes
./scripts/motor_control_run_rtl.ps1 -Suite an706-e4 -E4ZeroReplay -E4Cancel -RunDir .runtime/e4/review115/pl/replay_cancel
```

## Vivado 2026.1 构建与恢复

本机根目录为 `D:/Project/AXU5EV/.runtime/e4/d5`。从 t11 运行 [e4_hw.py](../../../../../scripts/e4_hw.py) 创建 d5。封存输入为 `D:/Project/AXU5EV/.runtime/t06_96/run3/formal`，使用与现有 GEM3 配套相同的厂商 PS 预设。`d4/app15` 未改。若从源头重建，传入尚不存在的新目录，保留 d5。

1. 2026-12-29 首次构建已完成八个子模块及顶层综合。按用户要求暂停时，`impl_1` 正处于 `opt_design` 的调试核生成阶段。旧记录 `vivado.log` 及 `hardware/project/ax02a_ps.runs/impl_1` 保留，工程内该旧任务可能仍显示 Running。
2. 恢复时从 t11 核实 RTL 未变。核对包内、d5 根目录及 Studio 参数文件逐字节相同。[配套校验](../../../../../scripts/e4_pair.py)检查 28 份生成子模块、E4 接线与两处综合宏。Vivado 打开 `hardware/project/ax02a_ps.xpr`，复查 9 份 DCP 均非空、状态为 `synth_design Complete!` 且 `NEEDS_REFRESH=0`。复用这些已完成的 d5 综合结果，无需重跑生成和综合。
3. 本机 `resume2.tcl` 与 `resume2.log` 记录恢复步骤。以原 `synth_1` 为父任务、原 `constrs_1` 和实现流程新建独立 `impl_2`。未使用增量检查点。维持默认放置及 `phys_opt_design -directive Explore`。复查 ILA，调用[统一报告与导出流程](../../../../../hardware/axu5ev/motor_control/an706_route.tcl)。未改 XDC、放宽约束或屏蔽警告。
4. 原 `design_1_adc_observer_0_0_synth_1/runme.log` 在校验约束后出现一次 `[Common 17-354] Could not open 'C' for writing`。原因未确认。该任务随后报告 0 critical warnings、0 errors，成功写出 DCP，顶层综合和新实现正常读入该文件。综合报告确认历史存储器为 512 × 2691 bit，推断 37 个 RAMB36 和 1 个 RAMB18。下列结论以实现后对约束、端点及导出文件的复核为准。

## 布线后核对

`hardware/reports/` 保留 27 份完整报告与核查文件。[摘录与哈希](route.txt)来自本次实现。所有 155892 条可布线网络已布通，布线错误为 0。时序覆盖现有 XDC 和目标器件 `xczu5ev-sfvc784-2-i` 的模型。布线器最后一次估算的 WNS 为 +0.003 ns，正式 `timing_summary.rpt` 与 `impl_2` 的布线后报告均为下表数值。

| 项目 | 余量（ns）与检查 |
|---|---|
| 最差建立侧、保持、脉宽 | +0.093、+0.010、+4.000。各类失败端点及无约束内部端点均为 0。 |
| 最紧路径 | 建立侧为观察器 `phase_reg[1]` 到 `auto_release_reg[0]/CLR`，50 MHz 至关联的 100 MHz 恢复检查。最紧保持路径在 SVPWM 除法流水线。 |
| PS 撤权 | `data_stop_q_reg` 到两个 `auto_release_reg/CLR` 的恢复余量均为 +3.378。 |
| 采集接口 | 17 条输入 max/min 各 +9.612/+18.560，4 条输出 +1.122/+3.362。总线偏斜最小余量 +9.202。 |
| 采样换算 | 预处理 max/min 前 20 条最小余量 +14.919/+0.019，乘法寄存器最小建立余量 +14.555。 |
| 引脚 | J15 25/25、J16 16/16 与所用 XDC、LVCMOS33 一致。11 路 J16 输出均为动态驱动，8 mA、SLOW。BUSY、ABZ、ERRI/ERRU 的 6 个异步输入沿用至首级同步寄存器的例外约束。 |
| 资源 | LUT 81317/117120，寄存器 93008/234240，块 RAM 82/144，DSP 453/1248。相对 d4，块 RAM 增加 37.5，DSP 数量不变。 |

- DRC 的 797 项警告与 d4 分类和数量一致。793 项为 DSP 流水级建议，另有 3 项 LUT 方程及 1 项无可布线负载提示。CDC 的 4 项 CDC-15 警告均在调试核 `dbg_hub`。
- 方法学报告保留 11 项 LUT 驱动异步复位、11 项 J16 外部输出延时未指定、2 项约束查找效率警告及 2 项时钟建议。时序结论限于已约束路径，余量较小，不能据此断定板外驱动传播延时、物理死区、故障关断时间或上电行为。
- 导出目录为 `D:/Project/AXU5EV/.runtime/e4/d5/hardware`，三份文件为 `ax04b_an706.bit`、`ax04b_an706.xsa` 与 `ax04b_an706.ltx`。XSA 各项 CRC 校验通过，内嵌和外部 BIT 逐字节一致。新导出的 LTX 保留 6/32/32/128 位 ILA 四探针，与 d4 的 LTX 哈希相同。HWH 两端连接为 323 位，手动继电器、门限、地址、时钟、参数及控制块绑定通过。仅离线检查，实机下载、运行、PWM 和负载验证均为 `NOT_RUN`。

在 t11 复核硬件配套可用下列命令。应用与启动项见[工作区指南](../../../../../docs/WORKSPACE_GUIDE_ZH.md)。

```powershell
$env:PYTHONPATH = (Resolve-Path scripts).Path
python -c "from pathlib import Path; from e4_pair import hardware; hardware(Path('D:/Project/AXU5EV/.runtime/e4/d5'))"
```
