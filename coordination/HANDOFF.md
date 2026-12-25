# AXU5EV 当前交接 · E4-2

[kazecode666/AXU5EV #108](https://github.com/kazecode666/AXU5EV/pull/108) 在 `codex/e4-2-preparation`。接续 [#107 已合并](https://github.com/kazecode666/AXU5EV/commit/640c6ddaf3b2694df65ce81558fc8a320230f417)，第 1–7 节离线交付、[第 9 节首轮审查修改](../verification/experiment/e4/app3/review1/README.md)及[第 10 节 Studio 优化和定向回环](../verification/experiment/e4/app3/ui/README.md)已提交，保留 Draft 等 ChatGPT 复审。**现场 NOT_RUN，正式功率包 NOT_GENERATED。** 合并与现场均由用户另行决定。

1. 从[交付索引](tasks/e4_2_preparation.md)进入[app3 清单与证据](../verification/experiment/e4/app3/README.md)。根目录 `D:/Project/AXU5EV/.runtime/e4/d1`，手动项 `MBDL4_E4_2_Manual` 用 app3 的 R5F_0 control、A53_0 network，App 0x45344103，PL 0x45345001，mbdl4-e4-2。旧 app2 和 MBDL4_E4_Manual 只整套回退。
2. [桌面 Studio](../verification/experiment/e4/app3/ui/README.md)依赖 `C:/Users/lww/.codex/worktrees/t11/AXU5EV`。保留此工作树。标题固定，版本从“设备状态 → 设备概览 → 系统信息”核对。须匹配 mbdl4-e4-2、App 0x45344103、PL 0x45345001、本地参数及 trip_ready=false。主目录检出 codex/sim-layout-local，三份 SLX 与实验记录未提交，勿覆盖。按[工作区指南](../docs/WORKSPACE_GUIDE_ZH.md)区分看模型、生成、打包、使用现成工程。本轮未操作模型。
3. 本轮 Studio 按每次反馈重新确认灯态和采样参数。重开双高须独立核实同次供电及本次灯灭，不能补发复位。PL 保留值不授予校准资格。仅重开趋势时保留本轮真实资格，既有窗口标“记录前已生效”。STOP 以回执后新状态及新采样共同核对。复审并另获现场许可后，按[操作卡及空表](../verification/experiment/e4/E4_2_ZH.md)在无母线、禁驱动条件下核对 24 V 启动锁存、人工单次复位、连续双高、独立灯态、QEP、默认三相校准、CH5 原码、实际六路禁止、STOP 后新帧和导出。不得重复 [E3](https://github.com/kazecode666/AXU5EV/pull/106) 单项动作。保护未配置，不放行功率。[CH5 依据与未决项](../verification/experiment/e4/app3/CH5_ZH.md)另行实测。
4. [白盒说明](../docs/AXU5EV_EXPERIMENT_WHITEBOX_ZH.md)与[实时接口](../integration/ps_pl/AX04B_INTERFACE.md)区分 1.175 与历史模型。首轮控制修订见 [#107 复核](../verification/experiment/e4/review1/README.md)。对齐超速、卸流超时、通信静默与行程余量仍待解决。双轴底板 [#101](https://github.com/kazecode666/AXU5EV/pull/101) 独立推进。

[上次完整交接](https://github.com/kazecode666/AXU5EV/blob/640c6ddaf3b2694df65ce81558fc8a320230f417/coordination/HANDOFF.md) · [历史交接](HANDOFF_HISTORY_2026-10-31.md) · [#98、Issue、开发分支与工作树处置建议](reports/e4_2_history.md)
