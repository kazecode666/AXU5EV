# E4-2 实机前准备与交付索引

[执行任务书与审查意见](https://github.com/kazecode666/AXU5EV/pull/108) · [E4-1 合并基线](https://github.com/kazecode666/AXU5EV/commit/640c6ddaf3b2694df65ce81558fc8a320230f417) · [E3 现场记录](https://github.com/kazecode666/AXU5EV/pull/106) · [app2 回退清单](../../verification/experiment/e4/review1/manifest.json)

## 操作约定

- 本台架每次 24 V 上电后 Fault_I 亮。开启共享缓冲，收到有效的 ERRI 低、ERRU 高后，按任务书在输出禁止、动力隔离且已核查故障原因的条件下人工请求一次 F_Reset。复查灯灭及连续有效双高后才进入校准。
- E4-2 允许在 CH5 未标定时独立完成三相零偏校准。保留 CH5 原码，母线换算与控制资格分开记录。禁驱动包保持禁止 ARM、吸合、使能及 PWM 输出。
- [E4-2 操作卡](../../verification/experiment/e4/E4_2_ZH.md)与新版工程须成套交付。旧 app2 仍执行原限制，不能用作新版操作验收。

## 交付记录

本地 Codex 在本分支按 PR 正文实施，并在此补齐实际提交与证据链接。发布任务书时仅有计划，现场实测为 `NOT_RUN`。

| 项目 | 应记录的内容 |
|---|---|
| 固件与上位机 | 新包路径、两核版本、PL 复用依据、Studio 加载位置、版本清单及回退 |
| 复位与校准 | 单次复位、有效反馈、三相校准、CH5 无资格和功率禁止的定向结果 |
| 工程说明 | 操作卡、白盒说明、PS–PL 时序、模型差异及历史事项索引 |
| 后续实验 | 未测项、现场需记录的数据、CH5 标定及首次功率实验前待决问题 |
