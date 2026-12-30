# E4-4B · 伺服退出、对齐接管与波形记录

[本分支任务书和验收项](https://github.com/kazecode666/AXU5EV/pulls?q=is%3Apr+head%3Acodex%2Fe4-servo-exit-and-scope) · [合并基线 #116](https://github.com/kazecode666/AXU5EV/pull/116) · [原操作卡](../../verification/experiment/e4/review116/CARD.md) · [原波形与位置页说明](../../verification/experiment/e4/review116/SCOPE.md)

分支 `codex/e4-servo-exit-and-scope` 从 [`f504832`](https://github.com/kazecode666/AXU5EV/commit/f50483232d48da9f15782d0201269bfc051296b7) 建立。起点为 d6、e4_03（1.179）、app17。以本分支 PR 正文为执行依据。以下为 2026-12-30 原版实测及复查入口，新增版本的验证结果由实施者另行补齐。

## 复查入口

| 现场问题 | 代码入口 | 复查依据 |
|---|---|---|
| 退出电流闭环后故障 17 | [共用退出与对齐](../../firmware/r5/motor_control/ax04b/e4_control.h) | 005 中给定已归零 10.8312 秒。请求退出后 1.0001 秒报错，卡在卸流、尚未正常关 PWM。检查等待和提交前复核两处 |
| 申请运行许可需分两次操作 | [运行条件](../../scripts/motor_control_studio/e4.py) · [控制器回读](../../firmware/r5/motor_control/ax04b/ax04b_main.c) | 一个「申请运行许可」入口，按需解锁并等本轮回读。驱动板复位（F_Reset）及继电器操作独立 |
| 对齐完成后需要再次使能 | [模式和给定](../../scripts/motor_control_studio/e4_setpoints.py) · [正常对齐](../../firmware/r5/motor_control/ax04b/e4_control.h) | 分段调试回 READY。正式运行由预选闭环连续接管，位置模式就地保持 |
| 故障后曲线滚空，记录难定位 | [实时页面](../../scripts/motor_control_studio/window.py) · [波形](../../scripts/motor_control_studio/charts.py) · [实验记录](../../scripts/motor_control_studio/experiments.py) | 005 为全程和首故障，006 为对齐卸流，007 为故障前 22.5745 秒的电流阶跃。按事件回看，保持保存提示一致 |

原始数据留在实验机。区分原版实测、改版离线验证和后续现场复测。本任务不含硬件操作授权。

## #117 实施与交付

[PR #117 原任务书与验收回填](https://github.com/kazecode666/AXU5EV/pull/117) · [结果与截图](../../verification/experiment/e4/review117/README.md) · [操作卡](../../verification/experiment/e4/review117/CARD.md) · [app18 清单](../../verification/experiment/e4/review117/manifest.json) · [Studio 使用说明](../../docs/MOTOR_CONTROL_STUDIO_ZH.md)

沿用 d6 与 e4_03。公共退出修复 `b8f255f`，双核 app18 及命令 `86a90d8`，Studio、回放与导出 `63ab81a`。已验证主机离线序列、Qt 与 C 回环、005～007 原件只读回放、固件构建和桌面入口。原版数据保留，回退按 #116 的 Studio 和双核配套进行。

本次板卡、JTAG、下载、供电、运动与实体驱动板验证均为 `NOT_RUN`。真实 ENCON 和 PWM、测量偏移、同基准对齐及同轮闭环复测留待现场。保持 Draft 待人工 Review。
