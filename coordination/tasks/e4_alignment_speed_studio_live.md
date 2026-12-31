# E4 · 初始对齐故障 14 与 Studio 实时波形整改

[PR #121 正文、验收与交付](https://github.com/kazecode666/AXU5EV/pull/121) · [前置 PR #120](https://github.com/kazecode666/AXU5EV/pull/120) · [原配套](../../verification/experiment/e4/review120/r4/README.md)

分支 `codex/e4-alignment-speed-studio-live` 基于 [main 474e8a9](https://github.com/kazecode666/AXU5EV/commit/474e8a97acb62312a5c098d852077aac8ae7364d)。建单提交仅增加本索引。由用户手动启动本地 Codex，按 PR 最新正文离线执行。

- [第 5 节 Review R1](../../verification/experiment/e4/review121/r1/README.md) · 首次请求 PWM 前复核、切换时间基准、阶段峰值和暂停标题。
- [第 4 节交付](../../verification/experiment/e4/review121/README.md)。无 PWM 输出及实际对齐时停用速度幅值判停，其余有输出时保留原阈值。核查初始对齐时的故障 14，区分 R5F 锁存、阶段峰值与 PC 趋势，修正已确认的问题。
- 实时缩放保留比例，暂停和回看由用户手动控制。优化刷新、中文录入和数值编辑，不增快捷键或复杂判断。
- 沿用 d6，在 e4_04 / package23 / app23 上修改。保留 e4_03 / app22 回退。提交到本分支，留待人工审查，不接板、不合并。
