# d6 / AN706 硬件构建与定向核查

> [R1 更新与复审结果](r1/README.md) · [当前双核配套清单](r1/manifest.json)。下文保留 R1 前的验收记录，d6 及 e4_03 继续复用。

**离线通过，硬件执行 `NOT_RUN`。** [完整配套及摘要](manifest.json) · [Vitis 操作](../../../../README.md#e4-vitis-debug) · [复建入口](../../../../simulation/MotorControl/README.md) · [PS/PL 语义](../../../../integration/ps_pl/AX04B_INTERFACE.md)

## 输入范围

- [电流环与控制接线](../../../../hardware/axu5ev/motor_control/rtl/control/e4_foc_connections.sv)沿用 d5，未改变通道方向、三相顺序、PI、时钟和死区。接口升级为 `0x45345006`，策略摘要包含 v_max=30 和 v_trip=100。新 PL hash **968149401**，SHA-256 `39b4c999052f1275f0e433eb51b194a6813299b717a9a46ec19f75ec469eaca4`。重新构建硬件和平台，保留 d5。
- 复用本地 `D:/Project/AXU5EV/.runtime/t06_96/run3/formal` 的冻结 FOC。为并行执行，先将 PL 输入固定在 t11 的 `.runtime/pr116/pl-inputs`，由本地 build_hw.py 调用 [e4_hw.py](../../../../scripts/e4_hw.py) 的 Vivado 构建段。仅供此轮硬件综合取源，固件只从 d6/package 使用最终 ERT 1.179。常规复建可直接从正式包在全新目录运行 e4_hw.py。
- 经 [e4_pair.py](../../../../scripts/e4_pair.py) 逐项核对实际综合清单与两个 IP Tcl。28 份生成 SV 逐字节相同，另用一份手写顶层接线，原始 DUT 保留作仿真对照。两套输入的全部 values、pl_hash、pl_sha256 相同。编译定义为 E4_CONTROL、MC_HASH=968149401、E4_I_TRIP_Q24=25165824、E4_U_Q24=51200、MC_ID=8388608、MC_IQ=20132659。

## XSim 与 Vivado 2026.1

使用 [定向 RTL 入口](../../../../scripts/motor_control_run_rtl.ps1) 的 `-Suite an706-e4 -E4ZeroReplay`。t11 下 `.runtime/pr116/rtl1/xsim.log` 及 summary.json 记录通过。完整位宽 dq / duty 等价核对 32 次，AN706_E4 checks=9833194、starts=13、held_drops=0，门槛和摘要与上表相同。

[硬件构建](../../../../hardware/axu5ev/motor_control/build.tcl)使用 d6 新建工程，synth_1 和 impl_1 完成。`.runtime/pr116/d6build.log` 包含 `AN706_R1_ROUTED_VETO_AUDIT_PASS` 和 `AN706_COMPLETE_CANDIDATE_PASS`。以下来自 `D:/Project/AXU5EV/.runtime/e4/d6/hardware/reports` 的布线后报告。

| 项目 | 最小裕量或结果 |
|---|---|
| 建立 / 保持 / 脉宽 | +0.680 / +0.009 / +4.000 ns，TNS、THS、TPWS 均 0，失败端点 0。保持裕量较小，换器件、约束或重新布线后应复核。 |
| ADC 输入 max / min | +9.648 / +18.547 ns，各 17 条 |
| ADC 输出 max / min | +1.495 / +3.226 ns，各 4 条 |
| 总线偏斜 | +9.163 ns |
| 完整性 | 155844 条已布通，路由错误 0，无约束内部端点 0。J15 25/25、J16 16/16 均与 XDC 及 LVCMOS33 一致，11 条输出驱动均为非常量。 |
| DRC / CDC | DRC 797 条警告，DPIP-2 271、DPOP-3 210、DPOP-4 312、PDCN-1569 3、RTSTAT-10 1。CDC-15 警告 4 条，源端和目的端均在 dbg_hub。与 d5 的类别和数量相同。未新增例外约束。 |

XSA 内 BIT 与外部 BIT 逐字节一致。核对实时接口基址 0x80002000、观察器基址 0x80000000、5000 周期、HWH 时钟 49999500 Hz、323 位帧和手动继电器路径。实验记录沿用标称 50 MHz tick。BIT、XSA 和 LTX 留在本地。

## Vitis Unified 2026.1 与交付复核

本机 `D:/Project/AXU5EV/.runtime/e4/d6/app17`。由[离线构建脚本](../firmware.ps1)从上述新 XSA 建立独立平台、FSBL、网络与控制工程。日志在 `d6/app17_build.log`，最终 PASS。13 条编译器 warning 均来自 platform/dual 下的厂商 BSP、lwIP 和 FSBL 源，例如 EMAC 配置初始化、旧头文件、未使用函数和 psu_init 宏重定义。双核应用源没有编译器 warning。

| 核查对象 | 结果 |
|---|---|
| 网络核 | A53_0，network 4 个编译单元，ELF 入口 0x10000000，SHA-256 `6aa8c87edffd4e8956e55e15d7568a35cd5f3d8445161b6a628434256936b87c` |
| 控制核 | R5F_0，control 8 个编译单元，ELF 入口 0x3c，SHA-256 `3571102356a1843af7fa9495c854f1ad4de81723eb24e2b9c134dc4742637631` |
| 绑定 | 两个 ELF 的加载段中均为固件输入提交 `8759e8b59957e53d38d7f730b1afc903f5d63da1`。与 Studio、参数指纹 `bbe2f676b7a7af7929bc99b213adeddc8e9209b2879a7c76cb6d59206414be90`、schema 8 和 ABI 0x45340008 匹配。之后的界面、测试和文档提交不改变固件身份。 |
| 启动配置 | `network/_ide/launch.json` 中 `MBDL4_E4_Unified_Auto` 配置 PL，工程内 BIT 与交付 BIT 相同。`MBDL4_E4_Unified_Manual` 不配置 PL。二者均系统复位、RPU split，使用 d6 的 platform/dual/export/dual/sw/boot/fsbl.elf 与 XFsbl_Exit，然后按 control、network 顺序加载，Stop At Entry 均启用。仅核对配置，未启动目标。 |
| 完整性 | 从 app17 复制 [manifest.json](manifest.json)，SHA-256 `fe7d8c0752b343b71846d93de0f14ca1998603510e4bda5e8f00e34e7357e524`。独立重算 26 份文件均与清单一致。硬件配套和 Vitis 产物保留在本机。 |
