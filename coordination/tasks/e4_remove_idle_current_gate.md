# E4-5A · 全面删除单相静止电流门槛

[本分支 PR 正文与验收项](https://github.com/kazecode666/AXU5EV/pulls?q=is%3Apr+head%3Acodex%2Fe4-remove-idle-current-gate) · [基线 #117](https://github.com/kazecode666/AXU5EV/pull/117) · [原配套](../../verification/experiment/e4/review117/CARD.md)

分支 `codex/e4-remove-idle-current-gate` 从 [`c45aff8`](https://github.com/kazecode666/AXU5EV/commit/c45aff840049397f76f882ea3cada5c01f6eb80f) 建立。用户手动启动本地 Codex。完整任务书以本分支 PR 正文为准。

- 2026-12-30，d6 / e4_03（1.179）/ app18 对齐并连续接管电流闭环。完成 id_ref 0 → 0.125 → 0 A，iq_ref 保持 0 A。下使能时出现故障 22，已保存 10.1 ms 卸流捕获和首故障。触发项以当轮锁存和采样为准。
- 去掉所有流程和模式中的单相 0.1 A 放行、等待和复查。检查 [R5F](../../firmware/r5/motor_control/ax04b/e4_control.h) 的共用入口与退出全程，包括关 PWM 后、撤使能和释放继电器。保留独立 1.5 Apeak 过流保护。
- [原主机用例](../../tests/e4_control.c) 需要随要求更新。同步处理 [CH5 复用](../../scripts/motor_control_studio/ch5_form.py) 和 [给定输入](../../scripts/motor_control_studio/e4_setpoints.py) 的现场反馈。

建单仅含本索引。后续实现、离线验证和现场复测分开记录。

[PR #118](https://github.com/kazecode666/AXU5EV/pull/118) · [app19 离线交付与故障核对](../../verification/experiment/e4/review118/README.md) · [操作卡](../../verification/experiment/e4/review118/CARD.md) · [清单](../../verification/experiment/e4/review118/manifest.json)。保持 Draft，等待人工复审。实机 NOT_RUN。

第 8 节复审基于 `4178a89`。[app20 四项修复与定向验证](../../verification/experiment/e4/review118/app20/README.md) · [逐拍对照](../../verification/experiment/e4/review118/app20/position.csv) · [app20 清单](../../verification/experiment/e4/review118/app20/manifest.json)。保留 app19 供对照。实机 NOT_RUN。

第 9 节复审基于 `16c8261`。[app21 速度环复位与定向验证](../../verification/experiment/e4/review118/app21/README.md) · [逐拍对照](../../verification/experiment/e4/review118/app21/speed_pi.csv) · [app21 清单](../../verification/experiment/e4/review118/app21/manifest.json)。保留 app20 及第 8 节证据。实机 NOT_RUN。
