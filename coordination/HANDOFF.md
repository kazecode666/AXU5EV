# AXU5EV 当前交接 · 统一 E4

[Draft #108](https://github.com/kazecode666/AXU5EV/pull/108) · `codex/e4-2-preparation`，审查基线 `90a24b9`。第 14 节 1 项 P2 和 3 项 P3 已离线复核，双核来源 `c919ccd6b6c01d0e5c325258eaa2cd92e0266fdd`。等待复审。实机、标定与现场功率放行 `NOT_RUN`。未连接、未下载、未通电。

1. [交付索引](tasks/e4_2_preparation.md) → [app6 配套、启动与证据](../verification/experiment/e4/review14/README.md)。`D:/Project/AXU5EV/.runtime/e4/d3`，手动项 `MBDL4_E4_Unified_Manual`，PL `45345003`、App `45344105`、schema 4。核对 A53 与 R5F 两个独立提交值及清单，同目录 app5 整套回退，禁止混用双核或借用 d2、d1。复审后由用户决定现场安排。
2. [桌面 Studio](../docs/MOTOR_CONTROL_STUDIO_ZH.md) 从 `C:/Users/lww/.codex/worktrees/t11/AXU5EV` 启动，保留工作树、主目录未提交模型和实验记录。旧版整体回退见[工作区](../docs/WORKSPACE_GUIDE_ZH.md)。
3. 保护已配置，台架依据仍缺。E4-2 另获许可后只按[无母线卡](../verification/experiment/e4/E4_2_ZH.md)做到三相与 STOP 核对。码 13 绑定一次复位，灯灭另确认。同一连接同次供电须核对停机及新双高，重新核灯与应用配置。若确认仅驱动板重新上电，先断开重连再走首次流程。复发或存疑 STOP 留证。END 仅适用于后续功率流程，不能代替仅反馈 STOP。CH5 后补，确认基准不会触发预充。[参数、许可及状态表](../verification/experiment/e4/review13/control.md)列出后续分级流程与未决实测。
4. [白盒说明](../docs/AXU5EV_EXPERIMENT_WHITEBOX_ZH.md)与[实时接口](../integration/ps_pl/AX04B_INTERFACE.md)区分 1.175 与历史模型。首轮控制修订见 [#107 复核](../verification/experiment/e4/review1/README.md)。对齐超速、卸流超时、通信静默与行程余量仍待解决。双轴底板 [#101](https://github.com/kazecode666/AXU5EV/pull/101) 独立推进。

[上次完整交接](https://github.com/kazecode666/AXU5EV/blob/640c6ddaf3b2694df65ce81558fc8a320230f417/coordination/HANDOFF.md) · [历史交接](HANDOFF_HISTORY_2026-10-31.md) · [#98、Issue、开发分支与工作树处置建议](reports/e4_2_history.md)
