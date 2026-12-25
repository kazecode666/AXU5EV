# E4-1 · 双核实机控制与驱动状态机

[PR #107 执行任务书](https://github.com/kazecode666/AXU5EV/pull/107) · [E2 双核工程](../reports/e2_dual_control.md) · [E3 现场结果](https://github.com/kazecode666/AXU5EV/pull/106) · [台架保护](../../simulation/MotorControl/T06.md)

基线为 `kazecode666/AXU5EV` 的 `e44714dbf12f3891cf4ec989c8b83a8effc8afe9`。在 `codex/e4-1-drive-control` 继续开发，任务与后续修订见 PR 正文。以下为设计目标，文末列出实现和验收记录。

## 操作约定

[首轮审查六项修订](../../verification/experiment/e4/review1/README.md)以 `b67448a` 为基线，使用 `app2` 和同版 Studio。预充须人工确认，确认后不依旧读数、稳定窗口和预充计时重新否决，保留独立保护。继电器须单独请求并另行确认触点。控制器接收单次请求后自行核对各阶段，Studio 显示进度并保留立即 STOP。对齐成功后等待手动启动，日常可从 RUN 直接结束实验。

| 操作 | PL 阶段目标 | 关键条件 |
|---|---|---|
| 首次对齐 | 0 → 1 → 3 → 7 | 核实反馈、三相校准、机械基准、预充和保护，依次准备、吸合、使能、人工对齐。 |
| 对齐完成或暂停 | 7 → 3 → 1 | 受控退出，先关 PWM 再撤 ENCON，RELCON 不释放。READY 保持心跳、联锁与连续反馈，无主动位置保持。 |
| READY 重启 | 1 → 3 → 7 | 核对有效基准和对齐，重新确认模式与给定，人工启动。 |
| 正常结束 | 7 → 3 → 1 → 0 | 受控减速、卸流，确认 PWM 禁止与驱动退出后再释放继电器、关闭共享缓冲。READY 可从 1 直接结束。 |
| 立即 STOP 或故障 | 任意阶段 → 禁止 | 立即撤权，抢占正常退出流程，清除旧启动资格，故障锁存。 |

阶段 1 只请求保持继电器，3 增加驱动使能，7 再请求 PWM。须单独核对最终输出与外部实际响应。R90 跨接触点，继电器释放后仍可能带电。

## 交付边界

- E4-1 完成离线控制链、保护、PL 与双核工程、Studio 及受影响的验证。保留既有 PI、五态对齐和手动 Start。
- 离线候选为 `i_trip=1.5 Apeak`、`v_trip=30 mm/s`、`v_margin=10 mm/s`。对齐全程保留真实测速与超速保护，单独评估速度峰值。候选未核准用于台架。
- 交付 E4-2 无母线禁驱动包、配套校验、操作卡和回退路径。正式功率包另需匹配的台架记录。当前不连接板卡、下载或上电。
- 等待用户复审，实机验证为 `NOT_RUN`。

## 实现与验收

[离线报告与复跑](../../verification/experiment/e4/README.md) · [工程清单](../../verification/experiment/e4/review1/manifest.json) · [控制帧与角差评估](../../verification/experiment/e4/control/README.md) · [RTL 波形](../../verification/experiment/e4/rtl/wave.svg) · [Studio 截图与导出](../../verification/experiment/e4/studio/README.md) · [E4-2 操作卡](../../verification/experiment/e4/E4_2_ZH.md)

默认候选只供后续无母线复核，未配置保护，拒绝 CLEAR 和 ARM。离线对齐大初差会达到超速门限，部分小初差在理想无摩擦模型中无法按时停稳。功率包 `NOT_GENERATED`，待实测及单独评审。

| 实现提交 | 内容 |
|---|---|
| [c24eda6](https://github.com/kazecode666/AXU5EV/commit/c24eda6e0750c95b3fb888cf32a63f558837e99f) | 从实机模型重生成重入位置基准并隔离台架与仿真保护 |
| [76a1b4c](https://github.com/kazecode666/AXU5EV/commit/76a1b4c304ea9b6d7e9f66333a202f41ab4fafab) | 接入同帧三相联锁、驱动状态机与有序降级 |
| [0861d43](https://github.com/kazecode666/AXU5EV/commit/0861d434e8359c646ba13f843e6c95f3a6ae90cf) | 通过双核邮箱传递状态和首故障并限制心跳续权 |
| [04b6666](https://github.com/kazecode666/AXU5EV/commit/04b66668f2f48da1555ed1dbefd32bf8f7773a77) | 无母线校准独立核对三相并保留预充电压联锁 |
| [ad23075](https://github.com/kazecode666/AXU5EV/commit/ad230757a7cf3f5106dbd616de2e5bcc8a7abbe0) | 接入 E4 人工确认、持续心跳、一键结束和停机记录 |
| [6cb5068](https://github.com/kazecode666/AXU5EV/commit/6cb5068b21fa0ba8d9673779085e8f6dbdce404c) | 单独构建禁驱动工程并校验硬件参数、双核映像和启动清单 |
| [06566b2](https://github.com/kazecode666/AXU5EV/commit/06566b2513994b09b4c463dd57772077066ba652) | 留存双路径 XSim 逐帧波形与快速禁止证据 |
| [7d35df3](https://github.com/kazecode666/AXU5EV/commit/7d35df39637a5e9e6ee0a58175f11cf04c4969b1) | 核对 ADC 与总线时序并留存禁驱动双核成套清单 |
| [598756d](https://github.com/kazecode666/AXU5EV/commit/598756dfaea3f2ce8f1ec2bdb8ef3f137b88f16d) | 修复启动取消、退级复核、复位绑定、速度标记和校准时限，更新双核接口 |
| [ba66961](https://github.com/kazecode666/AXU5EV/commit/ba66961bb0a031283ef94598d2db707a05ef3db9) | 修复慢回执下的调度、复位人工确认和首故障速度显示及导出 |
| [dfec1a8](https://github.com/kazecode666/AXU5EV/commit/dfec1a8afe038f232d13d796516c4c522b513e85) | 用 XSim 验证启动取消时的 PWM_EN 和六路引脚 |
