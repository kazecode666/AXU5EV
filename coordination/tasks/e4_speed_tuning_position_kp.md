# E4 · 速度环在线整定、起步摩擦补偿与位置环 Kp

[本分支 PR 正文与验收项](https://github.com/kazecode666/AXU5EV/pull/120) · [前置整改 #119](https://github.com/kazecode666/AXU5EV/pull/119) · [实机记录和软件基线](https://github.com/kazecode666/AXU5EV/blob/6e684143e6ebf3c4d6655b8314dd0decfe827cf5/verification/experiment/e4/review119/README.md)

分支 `codex/e4-speed-tuning-position-kp` 从 [main 3ad3ba1](https://github.com/kazecode666/AXU5EV/commit/3ad3ba145d742915648cbd2042a54a4b9bc2a5bd) 建单，目标为 main。建单提交仅增加本索引。产品实现接续 #119 最终合并版本，避免带入 #119 整批差异或覆盖其 Studio 修正。用户手动启动本地 Codex，完整任务与交付区见本 PR 正文。

- 优先解决有铁心直线电机起步后又停滞的问题。核对限幅、积分与原 DSP 摩擦补偿，验证正反向起步、持续运行、撤出及回零。
- 在 Studio 开放速度环 Kp、Ki、积分限幅和位置环 Kp 的在线写入及控制器实际采用值回读。保留 d6、e4_03（1.179）、app22 作为完整基线，不覆盖冻结产物。电流环 PI 后续单独安排。
- 仅按任务执行离线工作，保留手动给定、STOP 和原保护语义。接板、下载、上电、实机运动与合并留给用户另行决定。

## 交付

`922ea5e` 同步 #119 合并点 `d55fa75`。[第二阶段](../../verification/experiment/e4/review120/design.md) · [首轮交付](../../verification/experiment/e4/review120/README.md) · [第 8 节整改](../../verification/experiment/e4/review120/r1/README.md) · [第 9 节整改](../../verification/experiment/e4/review120/r2/README.md) · [第 10 节整改](../../verification/experiment/e4/review120/r3/README.md) · [第 11 节整改与当前配套](../../verification/experiment/e4/review120/r4/README.md) · [第四阶段人工复测卡](../../verification/experiment/e4/review120/CARD.md)。实机 NOT_RUN。
