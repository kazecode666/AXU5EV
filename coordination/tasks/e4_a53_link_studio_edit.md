# E4-5B · A53 通信管理与 Studio 给定编辑

[本分支 PR 正文与验收项](https://github.com/kazecode666/AXU5EV/pulls?q=is%3Apr+head%3Acodex%2Fe4-a53-link-studio-edit) · [基线 #118](https://github.com/kazecode666/AXU5EV/pull/118) · [app21 配套](../../verification/experiment/e4/review118/app21/README.md)

分支 `codex/e4-a53-link-studio-edit` 从 [`3ad3ba1`](https://github.com/kazecode666/AXU5EV/commit/3ad3ba145d742915648cbd2042a54a4b9bc2a5bd) 建立。完整的实机结果、通信明细、审查结论与整改要求见本分支 PR 正文。用户手动启动本地 Codex，保留 d6、e4_03（1.179）和现有实机基线。

- 以 2026-12-30 21:58:36 的 `drive-heartbeat` 请求 3677 为切入点，优先优化 A53 通信，保留 STOP 和现有保护，补齐断线证据。
- 同轮解决 Studio 实时刷新卡顿、鼠标选择文本、精确编辑与下发反馈，补齐速度闭环波形布局。

建单提交仅含任务索引，未修改控制、通信、模型或上位机代码。
