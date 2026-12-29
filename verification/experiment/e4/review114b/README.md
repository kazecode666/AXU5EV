# PR #114 复审交付 · d4/app13

[kazecode666/AXU5EV #114](https://github.com/kazecode666/AXU5EV/pull/114) · [操作卡](../review114/CARD.md) · [配套清单](manifest.json) · [短窗接口](../../../../integration/ps_pl/AX04B_INTERFACE.md#app13-首次对齐短窗) · [app12b 历史记录](../review114/README.md)

**仅离线核对，功率未放行。** 缺本配套的 `bench-v1`。现场 CH5 下发和新帧回读、首次对齐、真实运动、PWM 边沿和关断均未验证。行程按行程零点计算，不能保证动子只在对齐起点附近移动。独立核实净空、限位、急停与断能条件后，现场操作仍须另行授权。

## 阶段与首因

| R5F 阶段 | 有效测速的幅值判停 |
| --- | --- |
| 反馈、预充、驱动使能、已请求但尚未进入对齐 | ±30 mm/s 达到即停，保留启动前静止检查 |
| 回读已确认的初始对齐，含升流、保持、降流 | 不启用，无替代上限。速度、位移继续记录 |
| 正常完成或 END 切入 STOPPING、卸流、READY、运行和其他模式 | 切出后首次判定即恢复 ±30 mm/s，达到即停 |

沿用 `e4_adoption` 确认的控制阶段。行程、PL 与 R5F 相峰值 1.5 Apeak、编码器及测速有效性、驱动、CH5、心跳、STOP、卸流停稳与退出超时保留。位置环速度参考限幅仍为 20 mm/s。未改模型、PI、对齐曲线或 PL。

PC 趋势的 `e4_speed_trip_enabled` 和短窗的 `speed_trip_enabled` 取测量当拍，0 表示未启用，1 表示启用，缺失表示未知。测速有效性另看 `speed_valid`。首故障在 `first_state=7` 且 `first_v_limit_um_s=0` 时显示“对齐期间超速判停未启用”。`first_speed_valid=0` 时不把无效速度记为零。

## 定向验证

- [R5F 夹具](../../../../tests/e4_control.c) 23 项通过。正反方向均验证待采用时达到 30 mm/s 停机，三个对齐阶段 30 和 40 mm/s 均保留有效速度，正常完成、END 两条路径首次退出判定均在 30 mm/s 触发原因 14。对齐中越界、相峰值、测速无效、STOP 各自撤权。原角度用例 +5° 和 +45° 卸流超时 17，−90° 切出后超速 14。均为主机夹具结果。
- [Qt 回环](../../../../tests/test_e42_flow.py) `test_app13_delivery` 通过。沿用 app11 三点的原窗口、来源和身份，只更新本机待下发文件的目标提交。原顺序、先确认行程零点、重开趋势均可直接“仅应用 CH5”。未编辑提案按当前趋势重核，旧确认失效。取消零写入，一次确认仅发一次。回环新帧掩码 23，CH5 版本 3，G24 57638、B16 16013616，三相版本及偏置不变。G24 偏差 1 被拒绝，未保存成功结果。本机仍为 `pending`。
- 未放行时 PREPARE 禁用。仅在既有隔离夹具内模拟后续权限。阶段 6 的短窗就绪时，分别令反馈过期、三相资格失效、CH5 无效，均禁止启动并给出对应提示。条件恢复后按钮与提示同步。手动对齐至 READY、END 和短窗下载、重开、导出通过。256 点中首点读回 55，控制阶段 6，判停启用。后 255 点读回 63，控制阶段 7，判停停用。全窗测速有效，缺帧 0。[首故障及趋势回读](../../../../tests/test_e42_recording.py)通过。
- [Vitis 构建入口](../firmware.ps1) 使用 2026.1、原 d4 平台及 BIT、XSA、FSBL，新工作区 `D:/Project/AXU5EV/.runtime/e4/d4/app13`。复核导入源码、双核 ELF 内嵌提交、Auto / Manual 的配套路径及哈希。R5F_0 入口 `0x3C`，A53_0 入口 `0x10000000`。两核 `7a2fc9172998be95914f71f96283f16cb46d95f5`，桌面 t11 Studio `f7371c229e30c5bb94a59abb0af68062b9f38586`。一键项 `network → Debug → MBDL4_E4_Unified_Auto`，备用 `MBDL4_E4_Unified_Manual`。没有启动调试。
- d4 时序报告沿用，Vivado STA、R5F 专项实时性检查及实机验证均为 `NOT_RUN`。未运行 Vivado、模型生成、全量回归、测时或压力测试。

## 整套回退

已核对 [app12b 原清单](../review114/manifest.json) 和两个 Studio 入口。关闭 Studio 后，按[工作区指南](../../../../docs/WORKSPACE_GUIDE_ZH.md)切回 d4/app12b 的两份 `87a52c3` ELF、原启动项、`app12b-studio-aa5e020` 内的 Studio 快照和 P3.json。保留 app13 提案副本。禁止跨版混搭或沿用许可。
