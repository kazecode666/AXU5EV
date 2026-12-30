# E4-5B · A53 通信管理与 Studio 给定编辑

[本分支 PR 正文与验收项](https://github.com/kazecode666/AXU5EV/pull/119) · [基线 #118](https://github.com/kazecode666/AXU5EV/pull/118) · [app21 配套](../../verification/experiment/e4/review118/app21/README.md)

分支 `codex/e4-a53-link-studio-edit` 从 [`3ad3ba1`](https://github.com/kazecode666/AXU5EV/commit/3ad3ba145d742915648cbd2042a54a4b9bc2a5bd) 建立。完整的实机结果、通信明细、审查结论与整改要求见本分支 PR 正文。用户手动启动本地 Codex，保留 d6、e4_03（1.179）和现有实机基线。

- 以 2026-12-30 21:58:36 的 `drive-heartbeat` 请求 3677 为切入点，优先优化 A53 通信，保留 STOP 和现有保护，补齐断线证据。
- 同轮解决 Studio 实时刷新卡顿、鼠标选择文本、精确编辑与下发反馈，补齐速度闭环波形布局。

建单提交仅含任务索引，未修改控制、通信、模型或上位机代码。

## 交付 · 待人工复审

[app22 双核清单](../../verification/experiment/e4/review119/manifest.json) · [通信对时、离线验证与截图](../../verification/experiment/e4/review119/README.md) · [Studio 操作](../../docs/MOTOR_CONTROL_STUDIO_ZH.md) · [原入口和整套回退](../../docs/WORKSPACE_GUIDE_ZH.md)

双核源 `53cdaa9`。保留 app21、d6 与 e4_03。实机和运动 NOT_RUN，现场超时原因及低速跟踪待复核。
