# AXU5EV 当前交接 · 统一 E4

**[kazecode666/AXU5EV #114](https://github.com/kazecode666/AXU5EV/pull/114) · Draft 待审**　#113 已合并，沿用 t11 工作树 `codex/e4-first-pwm-alignment` 和桌面 Motor Control Studio。[首次对齐卡](../verification/experiment/e4/review114/CARD.md) · [复审验证和缺项](../verification/experiment/e4/review114d/README.md)。本轮仅离线，未连接实机。正式预充不再查 bench-v1 文件，不录入双表。实机操作另行授权。

**[app11 P3 三点](../verification/studio/ch5_recovery.md)**　已为 app15 准备本机待下发配置。原件只读，旧趋势不参与启动。开启 PC 趋势 → 本轮一键三相校准通过 → 实验准备 → 仅应用 CH5 → 一次确认同一套实物与来源。G24 57638、B16 16013616，第三点量化偏差 +0.117785 V。尚未实机下发或回读。先确认行程零点或重开趋势均可继续使用未改动提案，旧确认作废。停止或重连均不授权。

**[当前配套](../verification/experiment/e4/review114d/manifest.json)**　d4/app15 沿用原平台，行程与 1.5 Apeak 保护全程保留。仅实际进入 E4_ALIGNMENT 后停用超速判停，持续记录速度和位移。请求待采用、退出首拍及运行均为 ±30 mm/s 达到即停。另获现场放行后首次实验仅手动开始对齐，观察首窗及切角卸流，READY → END，无速度或位置 Start。原 d4/app14、app13、app12b 双核、两项启动配置、Studio 和 P3 提案保留，见[整套回退](../docs/WORKSPACE_GUIDE_ZH.md)。

**正式预充**　Studio 以双核固件完整 SHA 核对工作区。行程零点 → 准备预充 → 提交并确认对齐模式 → 反馈合格后 CLEAR → 显式 ARM。阶段 0 三路仍关。准备起满 10 秒只提醒一次。操作者结合现场电源侧实测和有效 CH5 判断，存疑勿点。单击「请求继电器吸合」仅发正式 RELAY。受理后核对阶段 1，另核实并确认实物触点。使能前看 Udc，44～50 V 仅提示，单击「请求驱动使能」后仍需手动开始对齐。运行不检查该参考窗口。FOC 同帧 12～60 V 资格、CH5 有效性和驱动故障联锁保留。板级过欠压阈值及物理动作尚未核实。

- **日常启动**　选 `network` 的一键项，只点一次 **Debug**。JTAG FSBL 检测到 `PL_DONE` 后解除 PS–PL 隔离并释放 PL 复位。下载和初始化无报错、两核停在入口后，先继续 R5F_0，等它显示 **Running** 再继续 A53_0。两核均为 **Running** 后连接 Studio。正常启动无需手动执行 Tcl 或读取隔离寄存器。
- **备用**　仅在一键方式不可用时，按 README 单独下载 PL，再用 **Program Device** 未勾选的备用项启动双核。
**[app7 两次码 20](../verification/experiment/e4/e4_3a_app7_field.md)**　两次均已完成零偏，PC 未采到首故障帧的三相和。接表是否相关未确定。1.48 V / 481 count 只作观察。保留 [app6 的 −30 mm/s 速度保护记录](../verification/experiment/e4/e4_3a_field.md)。100 mA 三相和仅用于每次 1024 点零偏验收。通过后所有阶段只显示与记录，含正式预充、ARM、对齐、运行及退出。相峰值、速度和其他保护保留。第二轮 d4 已增加独立 RELCON 控制，由现场人工核实预充，一次点击请求。无自动判定，未核实不得请求。PS 更新许可，PL 强制关闭驱动和桥臂。实机 CH5 下发与回读待核，功率未放行。
**E4-3A 实机记录**　[两份 app6 记录](../verification/experiment/e4/e4_3a_field.md)分别锁存原因 23、原始码 8 和原因 14、速度 −30 mm/s。后者达到阈值，动子是否被碰未证实。清锁存与再上电灯灭据操作者报告，未取得该次重开的原始码。B 记录以通信超时结束，最终停机与物理断能待核。app6 当时未取得有效 CH5 点。禁止把 1.47 V、旧轮约 12 V 或名义 ADC 端电压当标定点。功率未放行。

**[#109 已合并](https://github.com/kazecode666/AXU5EV/pull/109)**　[E4-2 现场](../verification/experiment/e4/review109/field.md)已完成一键启动、24 V 复位与三相校准，码 20、末次断开告警另案保留。[CH5 与刷新](../verification/experiment/e4/review109/README.md)有 47 项离线验证。

1. [交付索引](tasks/e4_2_preparation.md) → [app15 配套清单](../verification/experiment/e4/review114d/manifest.json)。PL `45345004`、App `45344106`、schema 6、ABI `0x45340006`。A53 和 R5F 均为 `2e5613c80e7d9da27fe2144b660ad296213fbffb`。中间目录 app12 不用于现场。整套回退见工作区指南。
2. [桌面 Studio](../docs/MOTOR_CONTROL_STUDIO_ZH.md) 使用[工作区指南](../docs/WORKSPACE_GUIDE_ZH.md)指定的桌面入口启动，保留工作树、主目录未提交模型和实验记录。旧版整体回退见[工作区](../docs/WORKSPACE_GUIDE_ZH.md)。
3. 保护已配置，台架依据仍缺。E4-2 按[无母线卡](../verification/experiment/e4/E4_2_ZH.md)做到三相与 STOP 核对。首次或清锁存回 STOP 后人工开反馈，码 8 直接累计，稳定码 13 才按当次编号人工复位一次。发出前自行转 8 则旧确认失效，零次复位。连续双高 100 帧后人工核灯，QEP 合格后重新应用参数与校准。旧值 1024 不授予资格。仅反馈时有效测速 5 ms 达 ±30 mm/s 即停。同一连接同次供电须核对停机及新双高，重新核灯与应用配置。若确认仅驱动板重新上电，先断开重连再走首次流程。复发或存疑 STOP 留证。END 仅适用于后续功率流程，不能代替仅反馈 STOP。本轮已生效的步骤跳过。单独应用或撤销 CH5 不修改三相零偏，确认基准不会触发预充。[参数、许可及状态表](../verification/experiment/e4/review13/control.md)列出后续分级流程与未决实测。
4. [白盒说明](../docs/AXU5EV_EXPERIMENT_WHITEBOX_ZH.md)与[实时接口](../integration/ps_pl/AX04B_INTERFACE.md)区分 1.175 与历史模型。首轮控制修订见 [#107 复核](../verification/experiment/e4/review1/README.md)。对齐超速、卸流超时、通信静默与行程余量仍待解决。双轴底板 [#101](https://github.com/kazecode666/AXU5EV/pull/101) 独立推进。

[上次完整交接](https://github.com/kazecode666/AXU5EV/blob/640c6ddaf3b2694df65ce81558fc8a320230f417/coordination/HANDOFF.md) · [历史交接](HANDOFF_HISTORY_2026-10-31.md) · [#98、Issue、开发分支与工作树处置建议](reports/e4_2_history.md)
