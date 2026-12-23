# E3 · 驱动板 ENCON 使能响应验证

本轮直接验证 MBDL4 对 `ENCON` 请求和撤销的响应。以 [PR #106 最新正文](https://github.com/kazecode666/AXU5EV/pull/106) 为准。原有 RELCON 单项工程可保留，继电器试验不作为 ENCON 的前置任务。Fault_I 指示灯的成因、维修和消灯不在本轮范围内。

## 实施清单

- [ ] 本地 Codex 在本分支离线实现、构建和测试独立 ENCON 工程。保留 [E2](https://github.com/kazecode666/AXU5EV/pull/103) 和正式保护配置，给出可识别的启动项、操作入口、回归结果与回退说明。
- [ ] 首张现场操作卡采用使能线已接入的接法。按 [V0.3 接口表](https://github.com/kazecode666/J16-MBDL4-Module/blob/22e5c67c94de88c4c7b50a6e7286e6700a51fe8e/hardware/v0.1/pin_connections.csv)，ENCON 从 J16.10 经转接板到 J2.8，连接驱动板数字口第 8 脚。保留必要反馈与控制地。默认低，接线、启动、开启共享缓冲均不得自动使能。
- [ ] 仅允许明确的单次 ENCON 请求，保留故障联锁和本地限时撤销。RELCON、PWM_EN 和六路 PWM 硬禁止，F_Reset 保持空闲。现场不接入其他动作线。
- [ ] 验证 STOP、超时、失联、复位、故障和反馈失效均撤销。恢复后保持禁止，不重放旧请求。
- [ ] 提交中文操作卡，分别记录请求结果、接口电平和驱动板允许状态。联锁阻止动作时记录原因，保留未验证项，不屏蔽或伪造 ERRI、ERRU。

## 验收记录

| 项目 | 离线验证 | 接口实测 | 驱动板响应 |
|---|---|---|---|
| 初始禁止及共享缓冲切换 | NOT_RUN | NOT_RUN | NOT_RUN |
| ENCON 请求与正常撤销 | NOT_RUN | NOT_RUN | NOT_RUN |
| STOP、超时及异常撤销 | NOT_RUN | NOT_RUN | NOT_RUN |
| 恢复后不自动使能 | NOT_RUN | NOT_RUN | NOT_RUN |

现场另行安排，母线物理隔离、确认储能释放、电机动力断开。无驱动侧独立证据时仅记录接口结果。Codex 本次不连板、不下载、不上电、不发实机命令，提交后保留 Draft 待复审。
