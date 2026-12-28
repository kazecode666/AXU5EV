# AXU5EV 当前交接 · 统一 E4

**[PR #113](https://github.com/kazecode666/AXU5EV/pull/113) · Studio · Draft 待审。** `fix/studio-record-name-ime` 延续 #112，桌面入口不变。[记录名称](../verification/studio/record_name_ime.md)改为同窗编辑，Qt 模拟通过，Windows 实际候选选词为 `NOT_RUN`。

**[d4/app11 现场三点](../verification/studio/ch5_recovery.md)**　2026-12-28 的 P3 实测已人工接受，未下发、未回读、无功率许可。设备状态 → 采样与校准 → CH5 标定 → 从 PC 趋势恢复 → `20261228_221228_CH5电压标定_005`。副本核对 6/10/10 点，候选 G24 57638、B16 16013616，量化偏差 +0.117785 V（+0.240868%）。无需重采。另获授权后，同一测量链、本轮三相校准通过且 PC 趋势记录中，按[操作说明](../docs/MOTOR_CONTROL_STUDIO_ZH.md)载入、复核并单独确认应用，再核新版本与三相不变。

**[配套](../verification/experiment/e4/review111c/README.md)**　此次仅离线修复与验证，上板另需许可。[一键 Debug](../README.md#e4-vitis-debug) 选 d4/app11，Auto 已勾选 Program Device，手动备用项未勾选。app7、d3/app9、d4/app10、原一键配置及实验原件保留，勿混用。

- **日常启动**　选 `network` 的一键项，只点一次 **Debug**。JTAG FSBL 检测到 `PL_DONE` 后解除 PS–PL 隔离并释放 PL 复位。下载和初始化无报错、两核停在入口后，先继续 R5F_0，等它显示 **Running** 再继续 A53_0。两核均为 **Running** 后连接 Studio。正常启动无需手动执行 Tcl 或读取隔离寄存器。
- **备用**　仅在一键方式不可用时，按 README 单独下载 PL，再用 **Program Device** 未勾选的备用项启动双核。
**[app7 两次码 20](../verification/experiment/e4/e4_3a_app7_field.md)**　两次均已完成零偏，PC 未采到首故障帧的三相和。接表是否相关未确定。1.48 V / 481 count 只作观察。保留 [app6 的 −30 mm/s 速度保护记录](../verification/experiment/e4/e4_3a_field.md)。100 mA 三相和仅用于每次 1024 点零偏验收。通过后所有阶段只显示与记录，含正式预充、ARM、对齐、运行及退出。相峰值、速度和其他保护保留。第二轮 d4 已增加独立 RELCON 控制，由现场人工核实预充，一次点击请求。无自动判定，未核实不得请求。PS 更新许可，PL 强制关闭驱动和桥臂。实机 CH5 下发与回读待核，功率未放行。
**E4-3A 实机记录**　[两份 app6 记录](../verification/experiment/e4/e4_3a_field.md)分别锁存原因 23、原始码 8 和原因 14、速度 −30 mm/s。后者达到阈值，动子是否被碰未证实。清锁存与再上电灯灭据操作者报告，未取得该次重开的原始码。B 记录以通信超时结束，最终停机与物理断能待核。app6 当时未取得有效 CH5 点。禁止把 1.47 V、旧轮约 12 V 或名义 ADC 端电压当标定点。功率未放行。

**[#109 已合并](https://github.com/kazecode666/AXU5EV/pull/109)**　[E4-2 现场](../verification/experiment/e4/review109/field.md)已完成一键启动、24 V 复位与三相校准，码 20、末次断开告警另案保留。[CH5 与刷新](../verification/experiment/e4/review109/README.md)有 47 项离线验证。

1. [交付索引](tasks/e4_2_preparation.md) → [app11 配套清单](../verification/experiment/e4/review111c/manifest.json)。PL `45345004`、App `45344106`、schema 6、ABI `0x45340006`。A53 和 R5F 均为 `100e965fbf7b6d346aa9fa467284df8163ff5114`。app8、app8b、app8c 均为旧判据的中间产物，禁止混用。优先回退到 d4/app10 双核及原启动项配 [de83567 Studio](../docs/WORKSPACE_GUIDE_ZH.md)，其他旧版有 d3/app9 配 060a36d Studio，或整套 app7 配 82b29b3 Studio 和原一键项。
2. [桌面 Studio](../docs/MOTOR_CONTROL_STUDIO_ZH.md) 使用[工作区指南](../docs/WORKSPACE_GUIDE_ZH.md)指定的桌面入口启动，保留工作树、主目录未提交模型和实验记录。旧版整体回退见[工作区](../docs/WORKSPACE_GUIDE_ZH.md)。
3. 保护已配置，台架依据仍缺。E4-2 按[无母线卡](../verification/experiment/e4/E4_2_ZH.md)做到三相与 STOP 核对。首次或清锁存回 STOP 后人工开反馈，码 8 直接累计，稳定码 13 才按当次编号人工复位一次。发出前自行转 8 则旧确认失效，零次复位。连续双高 100 帧后人工核灯，QEP 合格后重新应用参数与校准。旧值 1024 不授予资格。仅反馈时有效测速 5 ms 达 ±30 mm/s 即停。同一连接同次供电须核对停机及新双高，重新核灯与应用配置。若确认仅驱动板重新上电，先断开重连再走首次流程。复发或存疑 STOP 留证。END 仅适用于后续功率流程，不能代替仅反馈 STOP。本轮已生效的步骤跳过。单独应用或撤销 CH5 不修改三相零偏，确认基准不会触发预充。[参数、许可及状态表](../verification/experiment/e4/review13/control.md)列出后续分级流程与未决实测。
4. [白盒说明](../docs/AXU5EV_EXPERIMENT_WHITEBOX_ZH.md)与[实时接口](../integration/ps_pl/AX04B_INTERFACE.md)区分 1.175 与历史模型。首轮控制修订见 [#107 复核](../verification/experiment/e4/review1/README.md)。对齐超速、卸流超时、通信静默与行程余量仍待解决。双轴底板 [#101](https://github.com/kazecode666/AXU5EV/pull/101) 独立推进。

[上次完整交接](https://github.com/kazecode666/AXU5EV/blob/640c6ddaf3b2694df65ce81558fc8a320230f417/coordination/HANDOFF.md) · [历史交接](HANDOFF_HISTORY_2026-10-31.md) · [#98、Issue、开发分支与工作树处置建议](reports/e4_2_history.md)
