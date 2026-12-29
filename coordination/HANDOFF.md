# AXU5EV 当前交接 · E4-4B

**[kazecode666/AXU5EV #115](https://github.com/kazecode666/AXU5EV/pull/115) · Draft 待人工审查**　#114 已合入，基线 `4601fd7`。沿用 `C:/Users/lww/.codex/worktrees/t11/AXU5EV` 工作树、`codex/e4-polarity-control-modes` 分支及原桌面入口。此次只做离线开发与验证。未连接板卡、未操作 JTAG、未上电，现场操作须另行授权。

[操作卡与截图](../verification/experiment/e4/review115/CARD.md) · [交付索引](tasks/e4_control_modes.md) · [版本清单](../verification/experiment/e4/review115/manifest.json) · [工作区及回退](../docs/WORKSPACE_GUIDE_ZH.md) · [实时接口](../integration/ps_pl/AX04B_INTERFACE.md)

## 交给下一轮

1. 新工作区 `D:/Project/AXU5EV/.runtime/e4/d5/app16`。`network` 中一键 `MBDL4_E4_Unified_Auto` 和手动 `MBDL4_E4_Unified_Manual` 均绑定 d5。双核均核对 `2503e940db4b74a96966135b581ac57afabb230a`。不能混用 d4 和 d5 的 PL、平台、ELF、Studio 及 CH5 提案。
2. E4-4A 首次对齐升流时有单相过流及方向异常。保持 A/B/C、原码、QEP 和 PI，CH1～3 统一负增益。先离线审查，再由现场独立确认量程、极性、行程和保护。固定试验角能独立验证电压与电流，不能证明已定位磁极。速度和位置仍须有效对齐。新配套不沿用旧版“只做对齐”的功能限制。
3. [原 CH5 三点](../verification/studio/ch5_recovery.md)仍源自 app11。使用同一套实物时，长时趋势、三相零偏验收后点「仅应用 CH5」并核对来源。G24 57638，B16 16013616，须核实 CH5 回读和三相零偏未变。现场下发与实测待做。
4. 正式预充由人判断。运行许可不能代替吸合请求、触点确认、使能或手动启动。10 秒只提醒，44～50 V 只在使能前提示。单相 1.5 Apeak、行程及反馈保护全程有效，仅实际对齐时暂停 ±30 mm/s 超速幅值判停。100 mA 三相和只用于 1024 点零偏验收。
5. 趋势与短窗可并行。触发看实际采用版本。故障先核对首因和停机回读，再取独立故障拍和未下载短窗，随后再清锁存。实机相序、Udc、实际端电压、响应稳定性及 B2 口径见操作卡的待核项目。请保留现场原始目录。

## 历史记录

[上版完整交接](https://github.com/kazecode666/AXU5EV/blob/4601fd70a9f70904b407c3364c9e6c8f7092fe2d/coordination/HANDOFF.md) · [d4/app15](../verification/experiment/e4/review114d/README.md) · [历史索引](tasks/e4_2_preparation.md)

**[app7 两次码 20](../verification/experiment/e4/e4_3a_app7_field.md)**　两次均已完成零偏，PC 未采到首故障帧的三相和。接表是否相关未确定。1.48 V / 481 count 只作观察。保留 [app6 的 −30 mm/s 速度保护记录](../verification/experiment/e4/e4_3a_field.md)。100 mA 三相和仅用于每次 1024 点零偏验收。通过后所有阶段只显示与记录，含正式预充、ARM、对齐、运行及退出。相峰值、速度和其他保护保留。第二轮 d4 已增加独立 RELCON 控制，由现场人工核实预充，一次点击请求。无自动判定，未核实不得请求。PS 更新许可，PL 强制关闭驱动和桥臂。实机 CH5 下发与回读待核，功率未放行。
**E4-3A 实机记录**　[两份 app6 记录](../verification/experiment/e4/e4_3a_field.md)分别锁存原因 23、原始码 8 和原因 14、速度 −30 mm/s。后者达到阈值，动子是否被碰未证实。清锁存与再上电灯灭据操作者报告，未取得该次重开的原始码。B 记录以通信超时结束，最终停机与物理断能待核。app6 当时未取得有效 CH5 点。禁止把 1.47 V、旧轮约 12 V 或名义 ADC 端电压当标定点。功率未放行。
