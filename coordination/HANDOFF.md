# AXU5EV 当前交接 · 统一 E4

**E4 上板首选[一键 Debug](../README.md#e4-vitis-debug)。** [#108](https://github.com/kazecode666/AXU5EV/pull/108) 已合并，当前为 d3/app6。按[配置说明](../README.md#首次设置一键-debug)核实 d3 位流和 **Program Device** 勾选状态。可直接使用已配置好的 `MBDL4_E4_Unified_Manual`，另建 Auto 可选。

- **日常启动**　选 `network` 的一键项，只点一次 **Debug**。JTAG FSBL 检测到 `PL_DONE` 后解除 PS–PL 隔离并释放 PL 复位。下载和初始化无报错、两核停在入口后，先继续 R5F_0，等它显示 **Running** 再继续 A53_0。两核均为 **Running** 后连接 Studio。正常启动无需手动执行 Tcl 或读取隔离寄存器。
- **备用**　仅在一键方式不可用时，按 README 单独下载 PL，再用 **Program Device** 未勾选的备用项启动双核。

**2026-12-27 现场进度**　[本轮记录](../verification/experiment/e4/review109/field.md)已核对一键启动、双核联机、24 V 复位、灯灭与三相 1024 点。CH5 仅有观察。首故障码 20 待查，三次历史 STOP 逻辑通过，末次断开 R5_INVALID 与物理断能仍待核实。功率操作未放行。

**PR #109 离线进度**　[CH5 标定与刷新复核](../verification/experiment/e4/review109/README.md)共 47 项通过，Draft 待审。实机系数、应用与界面复测均为 `NOT_RUN`。

1. [交付索引](tasks/e4_2_preparation.md) → [app6 配套、启动与证据](../verification/experiment/e4/review14/README.md)。`.runtime/e4/d3` 下使用 `app6`，PL `45345003`、App `45344105`、schema 4。核对 A53 与 R5F 两个独立提交值及清单，同目录 app5 整套回退，禁止混用双核或借用 d2、d1。双核构建提交为 `c919ccd6b6c01d0e5c325258eaa2cd92e0266fdd`。
2. [桌面 Studio](../docs/MOTOR_CONTROL_STUDIO_ZH.md) 使用[工作区指南](../docs/WORKSPACE_GUIDE_ZH.md)指定的桌面入口启动，保留工作树、主目录未提交模型和实验记录。旧版整体回退见[工作区](../docs/WORKSPACE_GUIDE_ZH.md)。
3. 保护已配置，台架依据仍缺。E4-2 按[无母线卡](../verification/experiment/e4/E4_2_ZH.md)做到三相与 STOP 核对。码 13 绑定一次复位，灯灭另确认。同一连接同次供电须核对停机及新双高，重新核灯与应用配置。若确认仅驱动板重新上电，先断开重连再走首次流程。复发或存疑 STOP 留证。END 仅适用于后续功率流程，不能代替仅反馈 STOP。CH5 后补，确认基准不会触发预充。[参数、许可及状态表](../verification/experiment/e4/review13/control.md)列出后续分级流程与未决实测。
4. [白盒说明](../docs/AXU5EV_EXPERIMENT_WHITEBOX_ZH.md)与[实时接口](../integration/ps_pl/AX04B_INTERFACE.md)区分 1.175 与历史模型。首轮控制修订见 [#107 复核](../verification/experiment/e4/review1/README.md)。对齐超速、卸流超时、通信静默与行程余量仍待解决。双轴底板 [#101](https://github.com/kazecode666/AXU5EV/pull/101) 独立推进。

[上次完整交接](https://github.com/kazecode666/AXU5EV/blob/640c6ddaf3b2694df65ce81558fc8a320230f417/coordination/HANDOFF.md) · [历史交接](HANDOFF_HISTORY_2026-10-31.md) · [#98、Issue、开发分支与工作树处置建议](reports/e4_2_history.md)
