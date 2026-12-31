# E4-5B · 速度闭环零给定时的心跳回复超时

[PR #122 任务书、实机证据与验收](https://github.com/kazecode666/AXU5EV/pull/122) · [前置 #121](https://github.com/kazecode666/AXU5EV/pull/121) · [配套与回退](../../verification/experiment/e4/review121/r1/README.md) · [#119 通信记录](../../verification/experiment/e4/review119/README.md)

分支 `codex/e4-heartbeat-reply-timeout` 基于 [main abadf0d](https://github.com/kazecode666/AXU5EV/commit/abadf0dc0d2c327e875f7c45eecb2c8f984ed6cb)。建单只增加本索引。用户手动启动本地 Codex，按 PR 最新正文执行并回填验证结果。

- 对照 2026-12-31 17:26:17 的请求 `9802` 与同一启动周期重连后的诊断 `159`。PC 收到 1460 B 后超时，A53 已组装并交给应用发送队列，余下数据去向待查。
- 修复有证据的收发问题，精简常规心跳，验证多段回复、STOP 与失联。保留时限、保护、正常采集和现有 Studio 工作流程。不加复杂判断。
- 沿用 d6、e4_04 与 package23。保护 app23 原配套、app22 回退、用户工作区及原始记录。离线实现和验证，保留 Draft 待人工审查。现场操作另由用户决定。

## 离线交付

[复盘、测试和现场卡](../../verification/experiment/e4/review122/README.md) · [构建与配套](../../verification/experiment/e4/review122/build.txt) · [清单](../../verification/experiment/e4/review122/manifest.json)

`b1b2bcd` 发送及确认进度，`72feabb` 短心跳与双核，`681db37` Studio。现场 9802 尾部去向仍未知。保留原时限与保护，ARM 和运动 NOT_RUN，待人工 Review。

## R1

[对照证据和复测命令](../../verification/experiment/e4/review122/r1/README.md) · [原件脚本](../../verification/experiment/e4/review122/r1/PR122_ack_repro.py) · [清单](../../verification/experiment/e4/review122/r1/manifest.json)

`ae7901f` 处理 ACK 后栈内输出受阻，`60c1b2f` 更新配套，`bcfad78` 保留当前对齐状态、在同一退出事件内按拍补全告警。实机 NOT_RUN。
