# E4 工程统一与 E4-2 准备 · 交付索引

[执行任务书与审查意见](https://github.com/kazecode666/AXU5EV/pull/108) · [E4-1 合并基线](https://github.com/kazecode666/AXU5EV/commit/640c6ddaf3b2694df65ce81558fc8a320230f417) · [E3 现场记录](https://github.com/kazecode666/AXU5EV/pull/106) · [app2 回退清单](../../verification/experiment/e4/review1/manifest.json)

## [PR #114](https://github.com/kazecode666/AXU5EV/pull/114) · 首次对齐离线准备

[操作卡](../../verification/experiment/e4/review114/CARD.md) · [复审与验证](../../verification/experiment/e4/review114b/README.md) · [d4/app13](../../verification/experiment/e4/review114b/manifest.json)。承接已合并 #112、#113。本机 CH5 已准备，实机下发与功率放行均为 NOT_RUN。

## [PR #111](https://github.com/kazecode666/AXU5EV/pull/111) · 零偏验收与独立 CH5

[app7 两份记录](../../verification/experiment/e4/e4_3a_app7_field.md) · [取点与复用](../../verification/experiment/e4/review111b/README.md) · [第三轮软件验证](../../verification/experiment/e4/review111c/README.md) · [app11 清单](../../verification/experiment/e4/review111c/manifest.json)。d4/app11 支持 CH5 实测增益，独立 RELCON 由人工核实预充后点击请求。PS 通过 0xd8 更新许可，0xd0 请求并回读，PL 保持功率互锁。实机验证 NOT_RUN。

## [PR #110](https://github.com/kazecode666/AXU5EV/pull/110) · E4-3A

[app6 现场首因与原始码](../../verification/experiment/e4/e4_3a_field.md) · [app7 双核配套与定向复核](../../verification/experiment/e4/review110/README.md) · [操作卡](../../verification/experiment/e4/E4_2_ZH.md)

首次有效码 8 和人工复位前 13 转 8 均重新累计连续双高，稳定码 13 仍需当次确认。保留速度和功率保护。已合并。

## [PR #109](https://github.com/kazecode666/AXU5EV/pull/109) · 2026-12-27

[现场记录与三次 STOP 核对](../../verification/experiment/e4/review109/field.md) · [一键 Debug](../../README.md#e4-vitis-debug) · [操作卡](../../verification/experiment/e4/E4_2_ZH.md)

app6 一键 Debug、双核联机、24 V 复位与三相校准已观察。CH5 仅有原码与单工况仪表读数，码 20、末次断开及物理断能仍待查。未放行功率。

[离线复核与回退](../../verification/experiment/e4/review109/README.md) · [CH5 标定](../../verification/experiment/e4/review109/CH5_ZH.md) · [实时刷新对照](../../verification/experiment/e4/review109/refresh.md)。47 项定向离线通过，已合并。以下为 #108 历史记录。

## 第 14 节 · app6 交付

[app6 逐项复核、原始读数与构建](../../verification/experiment/e4/review14/README.md) · [清单](../../verification/experiment/e4/review14/manifest.json) · [无母线卡](../../verification/experiment/e4/E4_2_ZH.md)

在 `90a24b9` 上完成正常 END 与同连接重开、可见变量迁移、24 V 分支提示和旧 ABI 握手。d3 平台复用，app6 双核源码 `c919ccd6b6c01d0e5c325258eaa2cd92e0266fdd`。保留 d3/app5 回退，当时现场 `NOT_RUN`。

## 第 13 节 · 回退基线

[app5 证据、复核及回退](../../verification/experiment/e4/review13/README.md) · [状态与接口变更](../../verification/experiment/e4/review13/control.md) · [CH5](../../verification/experiment/e4/review13/CH5_ZH.md) · [无母线卡](../../verification/experiment/e4/E4_2_ZH.md)

保持 Draft 待复审。d3/app5 继承统一控制工程。END、STOP 分开核对，退出重开不复用确认。校准旧结果隔离，CH5 认可增益统一生成，负半码只用于未确认的预充等待。双核上报独立构建提交。旧布局、零流窗口和首故障电流有效性见本轮证据。现场、台架放行均 `NOT_RUN`。以下保留各轮历史。

## 第 12 节与第 11.2 节 · 历史交付

[本轮交付与分层证据](../../verification/experiment/e4/unified/README.md) · [参数审计与迁移表](../../verification/experiment/e4/unified/control.md) · [统一构建](../../simulation/MotorControl/README.md) · [工作区](../../docs/WORKSPACE_GUIDE_ZH.md) · [CH5 表单与复核](../../verification/experiment/e4/unified/CH5_ZH.md)

`d2/app4` 为同套工程，从反馈、独立校准到分级控制。保护初值 1.5 Apeak、30 mm/s、10 mm/s，台架审核和现场均 `NOT_RUN`。本次只做离线构建及定向验证。第 11.2 节的列表、导航、诊断和双高进度见[界面证据](../../verification/experiment/e4/unified/README.md#studio)。第 11.1 节仅反馈结束入口保留 STOP。第 8 节继续排期。

## 操作约定

- 本台架每次 24 V 上电后 Fault_I 亮。开启共享缓冲，收到有效的 ERRI 低、ERRU 高后，按任务书在输出禁止、动力隔离且已核查故障原因的条件下人工请求一次 F_Reset。复查灯灭及连续有效双高后才进入校准。
- CH5 留空可先校三相。无母线阶段不发功率请求，结束点 STOP 并核对新状态和新采样。其余阶段需另行决定，不按阶段更换参数或工程。
- [E4-2 操作卡](../../verification/experiment/e4/E4_2_ZH.md)与新版工程须成套交付。旧 app2 仍执行原限制，不能用作新版操作验收。

## 历史交付 · 以下为 app3 及更早范围

### 第 10 节 · 上位机界面与功能优化

[当前实窗对照、分项验证与日志](../../verification/experiment/e4/app3/ui/README.md) · [Studio 使用说明](../../docs/MOTOR_CONTROL_STUDIO_ZH.md) · [操作卡](../../verification/experiment/e4/E4_2_ZH.md)

在 `7e166f3711e52fca5018a1f68287a1d9cb4a2e19` 上接续。标题固定为 AXU5EV Motor Control Studio。设备概览 → 系统信息核对 mbdl4-e4-2、App 0x45344103、PL 0x45345001、本地参数版本匹配及禁止驱动标志 trip_ready=false。左上硬件控制和右上 STOP 跨页保留。接口会话、PC 趋势、Trace 使用同一记录库。P3-3 仅重开趋势时不再重报配置或校准生效。第 9 节及原报告保留，旧截图和菜单名仅作历史对照。未重打包。现场 NOT_RUN，保留 Draft 等待复审。

## 第 9 节 · 首轮审查修改

[逐项说明、提交 SHA 与复核方法](../../verification/experiment/e4/app3/review1/README.md) · [核灯前停机](../../verification/experiment/e4/app3/review1/stop_before_lamp.json) · [两轮趋势](../../verification/experiment/e4/app3/review1/trend.csv) · [第二轮归档](../../verification/experiment/e4/app3/review1/round_2.json)

在 [b8e7a04](https://github.com/kazecode666/AXU5EV/commit/b8e7a0446e1b63fb0b0ce6f35aa01cb43aedfe77) 上修订 Studio 和操作卡。每轮核灯、同次供电重开人工核实、本轮配置与校准回读、历史基线、STOP 新状态和新采样均有离线用例。补全白盒仿真首段和 E4 当前包入口。四组 27 项通过。未改动 app3 固件、PL 或模型，保留首轮原报告。现场 NOT_RUN，等待 ChatGPT 复审。

## 交付记录

本轮在 `codex/e4-2-preparation` 从 3465d15 接续，按第 1–7 节离线交付。现场 NOT_RUN，功率包 NOT_GENERATED。保留 Draft 等待复审。最后的交付索引提交 SHA 见 [#108 会话](https://github.com/kazecode666/AXU5EV/pull/108)。

| 分项 | 入口与结果 |
|---|---|
| 1、6 工程身份 | [app3 清单、编译范围与回退](../../verification/experiment/e4/app3/README.md) · [桌面入口](../../verification/experiment/e4/app3/desktop.md)。只重建双核应用，沿用禁驱动 PL，原 app2 保留。 |
| 2 复位 | [R5F 指令与反馈](../../firmware/r5/motor_control/ax04b/e4_control.h) · [异常与超时](../../verification/experiment/e4/app3/control.txt) · [双核编号与掩码](../../verification/experiment/e4/app3/dual.txt)。禁驱动仅稳定码 13 可人工请求，PL 单次响应与双高、灯态分开。 |
| 3 校准 | [CH5 核实方法](../../verification/experiment/e4/app3/CH5_ZH.md) · [记录表](../../verification/experiment/e4/app3/ch5_points.csv)。掩码 7、15、23、31 及重校通过，功率配置缺 CH5 被拒。 |
| 4、7 Studio | [操作卡与图示](../../verification/experiment/e4/E4_2_ZH.md) · [使用说明](../../docs/MOTOR_CONTROL_STUDIO_ZH.md) · [实际 Qt 全流程](../../verification/experiment/e4/app3/flow.txt) · [实验记录](../../verification/experiment/e4/app3/experiment_excerpt.json) · [趋势选列](../../verification/experiment/e4/app3/trend_excerpt.csv)。本机模拟，未测实物。 |
| 5 工程说明 | [首页](../../README.md) · [交接](../HANDOFF.md) · [工作区](../../docs/WORKSPACE_GUIDE_ZH.md) · [仿真](../../simulation/README_运行说明.md) · [构建](../../simulation/MotorControl/README.md) · [白盒](../../docs/AXU5EV_EXPERIMENT_WHITEBOX_ZH.md) · [分版本时序](../../integration/ps_pl/AX04B_INTERFACE.md) · [历史事项建议](../reports/e4_2_history.md) |

### 功能提交

- 固件、配套构建、主机测试 [`3d7d1d64a299a6630c11dec4b26b590fce3ec4ff`](https://github.com/kazecode666/AXU5EV/commit/3d7d1d64a299a6630c11dec4b26b590fce3ec4ff)
- Studio 操作及记录 [`f9aaac852bacf151b13fd8f074790b24243f48b5`](https://github.com/kazecode666/AXU5EV/commit/f9aaac852bacf151b13fd8f074790b24243f48b5)
- 全流程回环、截图与清单 [`f2a096416ef8a4c902f2d7b4335da05f8458420b`](https://github.com/kazecode666/AXU5EV/commit/f2a096416ef8a4c902f2d7b4335da05f8458420b)
- 操作卡、标定与现场表 [`17f3513c492ac47d40ef641213b9ccb746686d7c`](https://github.com/kazecode666/AXU5EV/commit/17f3513c492ac47d40ef641213b9ccb746686d7c)
- 白盒、时序与工作区 [`dea66555fd97540e8cbcf4baea0bead9b6f46e35`](https://github.com/kazecode666/AXU5EV/commit/dea66555fd97540e8cbcf4baea0bead9b6f46e35)

## 第 8 节 · 仅排期，未执行

- E4-2 现场另获授权后按操作卡验收新版流程、稳定诊断和实物状态。保留 E3 结论。
- 其后单独做 AQM30-B2 E4 对照仿真，保持两套独立模型与研究配置。对比 PI、限幅、调度、测速、启动与负载，仅按可读性局部调整紫色分区和 Host / Alignment_Task / Motion_Control 布局。
- E4-3 核实 CH5、辅助供电电位、触点、预充、相电流增益极性、硬件限流、急停、行程及保护。1.5 Apeak / 30 mm/s / 10 mm/s 仍仅供离线研究，功率包另审。
- E4-4 前处理[初始角差与失联](../../verification/experiment/e4/control/README.md)。历史版本 +5°、+15° 卸流超时，+45°、−90° 超速。app13 的退出首拍及卸流结果见[复审](../../verification/experiment/e4/review114b/README.md)。1.9 kg 仅为线圈质量。补测总质量、摩擦和 5 ms 测速窗，分析升降流敏感性。500 ms 静默在 20/30 mm/s 下匀速位移 10/15 mm，两软件边界仅差 10 mm，另计抖动、关断与滑行。核实功率 STA、首沿取消和实际关断。
- E4-4 至 E4-5 规划 10 kHz 板内触发短窗与分段上传，含三相、dq 给定与反馈、dq 电压、电角度、母线、占空比、饱和、故障及采样号。依次推进对齐、电流、速度、位置。E5 性能与整定，E6 高带宽电流控制对比，再推进多轴与自研底板。
