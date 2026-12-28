# PR #111 第三轮 · CH5 重入与零偏附近回读

[kazecode666/AXU5EV #111](https://github.com/kazecode666/AXU5EV/pull/111) · [app11 清单](manifest.json) · [离线验证摘录](offline.txt) · [操作卡](../E4_2_ZH.md) · [第二轮现场流程与图示](../review111b/README.md#现场流程)

本轮只改 P1、P2。问题来自静态审查，复现使用主机软件回环。板卡连接、下载、Debug、上电、触点和功率实验均为 `NOT_RUN`，功率未放行。

## P1　独立模式重入

- [R5F 参考提交入口](../../../../firmware/r5/motor_control/ax04b/ax04b_main.c)在整个 `E4_CH5_MODE` 期间跳过普通参考提交。继续采样、精确 ACK、心跳、STOP 和故障撤销。退出后按原条件恢复提交。保留三相校准和 CH5 参数。三相和 100 mA 仍仅用于 1024 点零偏验收。
- [主机 PL](../../ax04b/test_r5_runtime.c)按 d4 独立模式拒绝所有 COMMIT。旧固件 `de83567` 在有效电压重入、模式内无效转有效两条路径均触发一次拒绝和码 10。[定向用例](../../../../tests/e4_control.c)修复后 8/8 通过。

| 检查 | 主机结果 |
|---|---|
| 有效电压下两次进入 | 独立期间 IRQ/ACK 56/56，普通 COMMIT 尝试 0。重入时 RELCON 关，重新点击后仅 RELCON 有效。第一次退出后接受 2 次提交，三相版本 25、CH5 版本 26、G24 51202、B16 6586368 保持。 |
| 独立期间调压 | IRQ/ACK 102/102，普通 COMMIT 尝试 0，随后注入驱动故障 14，按原因 21 撤销。 |
| 退出后强制拒绝 | 仍按码 10 处理。正常释放、STOP、失联、超时及故障撤销通过。 |

进入不吸合。操作者本人按已验证的现场方法确认预充，再点一次“请求继电器吸合”，另核实触点。ENCON、PWM_EN 和桥臂保持关闭。释放后重入须重新判断、点击。未具备现场依据时保持释放。逻辑验证不证明实物动作。

## P2　采样有效位与配置分开

[R5F 与 A53 接口](../../../../integration/ps_pl/AX04B_INTERFACE.md)沿用四帧 PS 历史，同时匹配采样号和时标。A53 在 `sample` 回复的 `e4.sample_bus_valid` 给出对应 IRQ 的电压有效位。`e4.flags` bit3 保留实时语义，`bus_sample` 是生效回执。双核共享布局、ABI、PL 接口及参数不变。

- [双核 C 回环](../../../../tests/test_e4_pair.py)分步推进 IRQ 与诊断。偏置 100.5 count、G24 51199，100 → 101 和 101 → 100 各滞后一帧（500 个采样号单位、5000 tick）。三相、掩码 23 与 CH5 版本保持。原码 100 对应空值，101 按 Q24 取偶为 25600，即 0.00152587890625 V。错增益仍报 24/12。
- [Studio 会话](../../../../tests/test_ch5_session.py)用 G24 51200 覆盖双向错帧、缺有效位、整组 PS 暂缺与恢复。缺组时编码器代号 0 是占位，保留已核配置，不认定当前帧通过校验。实际编码器资格丢失或代号变更、同帧矛盾、版本、掩码、偏置、增益及电压换算不符仍拒绝。每帧只显示本次采样。初次应用等待一致回读，正式预充及功率动作继续要求匹配且有效的采样和实时资格。
- [Qt 与双核 C](../../../../tests/test_e42_flow.py)核对半计数、空值趋势记录、恢复、撤销和错增益。半计数在 Qt 边界注入，C 回环另测真实配对路径。另核对预充正常停止和反馈重启使原申请失效。正式保护、判据和阈值未修改。

## 软件配套和回退

- P1 `6d208a096c3159e2c59393a8c338589e79489723`。P2 及双核固件 `100e965fbf7b6d346aa9fa467284df8163ff5114`。Studio 最后一次修改 `a3064d20eee0047ba87fdbe90fa709fd7331872c`，仅补充缺组处置和测试。两个 ELF 加载段中的完整提交一致。R5F_0 入口 `0x3C`，A53_0 入口 `0x10000000`。
- [app10 基准](../review111b/manifest.json)与 app11 清单分别核对 26/26 项。23 项共用文件的 SHA-256 一致。复用 d4 BIT、XSA、LTX、已导出平台及 FSBL。XSA 内、独立文件和两套一键入口的 BIT 逐字节一致。清单中的时序数据引用 d4 既有报告。本轮 Vivado 综合、布局布线及硬件生成均为 `NOT_RUN`。
- 在 t11 源码工作树使用 [firmware.ps1](../firmware.ps1) 的现成平台分支，Vitis 2026.1 仅构建应用。[配套核对](../../../../scripts/check_a53_ro.py)通过。工作区 `D:/Project/AXU5EV/.runtime/e4/d4/app11`，FLOW → network → Debug → Open Settings。首选 `MBDL4_E4_Unified_Auto`，Program Device 已勾选。备用 `MBDL4_E4_Unified_Manual` 未勾选。两项用工作区相对路径加载当前双核。详见[一键配置](../../../../README.md#e4-vitis-debug)。
- [桌面 Studio](../../../../docs/WORKSPACE_GUIDE_ZH.md)起始目录仍为 `C:/Users/lww/.codex/worktrees/t11/AXU5EV`。app10 原双核及启动项未覆盖，基线 30 个文件构建前后哈希一致。回退整套使用 `d4/app10` 和 `D:/Project/AXU5EV/.runtime/e4/app10-studio-de83567`。回退快照 68 个文件与 `de83567` 一致。两个入口均用原解释器离线加载并核对模块来源，初始断开。
