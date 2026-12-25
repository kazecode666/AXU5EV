# E4-2 前的历史事项与工作树核对

2026-12-25，在 [#108](https://github.com/kazecode666/AXU5EV/pull/108) 初始提交 [3465d15](https://github.com/kazecode666/AXU5EV/commit/3465d15f337cc64e406930627b4c0add88622d83) 核对 [kazecode666/AXU5EV](https://github.com/kazecode666/AXU5EV)。GitHub 有 17 个开放 Issue，开放 PR 为 #98、#101、#108，三者均为 Draft。下表是建议。没有关闭事项、合并分支、清理工作树或改动原始记录。

## #98 为什么仍要单列

[T07 同步任务](https://github.com/kazecode666/AXU5EV/pull/98)的[执行回复](https://github.com/kazecode666/AXU5EV/pull/98#issuecomment-7826289172)对应 `61f26f5`。[远端最新报告](https://github.com/kazecode666/AXU5EV/blob/1a49a5107fe54be820da071117012c71ecbcb9db/coordination/reports/t07_main_sync.md)记录 12 月 18 日同步到 [#96 的 9cc1890](https://github.com/kazecode666/AXU5EV/commit/9cc189002d55745281cf980d93c978c5b1b082e0)、三份本地模型与照片保全、同名模型和路径核查。该快照只说明当时的结果。

- [#98 头与本轮主线的差异](https://github.com/kazecode666/AXU5EV/compare/640c6ddaf3b2694df65ce81558fc8a320230f417...1a49a5107fe54be820da071117012c71ecbcb9db)为远端 T07 另有 3 个提交，落后主线 72 个提交，涉及首页、交接、运行说明与 T07 报告。建议保留报告链接，按原同步范围单独复审收尾，避免把旧入口说明整体并回。
- 本地 `main` 仍为 `9cc1890`，相对 `origin/main` 的 [#107 合并点 640c6dd](https://github.com/kazecode666/AXU5EV/commit/640c6ddaf3b2694df65ce81558fc8a320230f417)少 84 个提交。`D:/Project/AXU5EV` 实际检出 `codex/sim-layout-local`（`38876ca`），与远端主线各有 4 和 79 个对方不可达的提交，包含整理与 E1 相关工作。先核对[已合并的整理](https://github.com/kazecode666/AXU5EV/pull/102)和 [E1](https://github.com/kazecode666/AXU5EV/pull/99)的等价变更，再单独安排本地同步。
- 保护主目录中修改过的 `simulation/experiment/pl/AXU5EV_Experiment_PL_HDL.slx`、`simulation/tests/encoder/AXU5EV_Encoder_Angle_HDL.slx`、`simulation/tests/encoder/AXU5EV_Encoder_Components.slx` 以及 `实验记录/`。本次没有执行 T07 的同步步骤，也未确认任何打开模型的内存状态。

## Issue 与现场证据

| 开放事项 | 可以签收或沿用 | 仍缺的证据与建议 |
|---|---|---|
| [#15 AX-02A](https://github.com/kazecode666/AXU5EV/issues/15) | [#16](https://github.com/kazecode666/AXU5EV/pull/16) 的目标编译、motion 和 alignment/reset 逐帧回放、[TTC 计时](ax02a_full_board_results_2026-11-02.md) | 需决定 A1 物料及 PCB 版本、A4 用 R1 mode1 覆盖原阶段口径、A5.6 独立冷启动与冷缓存缺证、A6 签核。建议按已测负载限定收尾，不重做完整回放。 |
| [#30 AN9238](https://github.com/kazecode666/AXU5EV/issues/30) | [#31 的 J15 数字采集链](ax03b2_adc_j15.md)和该 Issue 中 64 条零流观察 | 缺两路 ADC 时钟实测和已知输入下的对应、极性、比例与波动。可按原设备范围归档，保留缺项。当前 AN706 的标定另算。 |
| [#40 数字链](https://github.com/kazecode666/AXU5EV/issues/40) | [#41](https://github.com/kazecode666/AXU5EV/pull/41) 的整链 RTL、STA 及 PWM 局部 SDF 两角[证据](../../verification/motor_control/results.json) | 完整网表动态 SDF 仍为 slow/max `NOT_COMPLETED`、fast/min `NOT_RUN`。建议限定离线收尾。硬件与运动归 #42，旧 R02 的 [#44 时延签核](irq_timing_r02_t4_2026-11-24.md)不可移作 E4 实测。 |
| [#42 AQM 集成](https://github.com/kazecode666/AXU5EV/issues/42) | [#48 R1](ax04b_hardware_binding.md)、[SELFTEST](motor_control_gem3.md)、下列 AN706 反馈及 [E3 现场](https://github.com/kazecode666/AXU5EV/pull/106) | 保持开放。当前包先查无母线启动和禁止态。电流标定、机械尺度与方向、运动总质量、独立限位、驱动实际响应、功率版时延和后续闭环分别验收。 |
| [#65 Studio](https://github.com/kazecode666/AXU5EV/issues/65) | [#66 趋势、游标、统计和 Trace 回看](../../verification/experiment/motor_control_studio/issue65/README.md) | 建议按 PC 功能收尾，旧 Qt 回环不能证明实际通信与功率响应。 |
| [#67 V2.1](https://github.com/kazecode666/AXU5EV/issues/67) | [#68 全局监视、CSV 回看及差分](../../verification/experiment/motor_control_studio/issue67/README.md) | 可按原交付收尾。双记录叠加、双游标等延后需求按实际使用另排，保留现场可用性复核。 |
| [#71 V2.2](https://github.com/kazecode666/AXU5EV/issues/71) | [初审](https://github.com/kazecode666/AXU5EV/issues/71#issuecomment-7303840019)后由 [#73 诊断分区及状态解析](../../verification/experiment/motor_control_studio/issue71/README.md)合入 | 可按原诊断版本收尾。现用 [#104](https://github.com/kazecode666/AXU5EV/pull/104)、[#105](https://github.com/kazecode666/AXU5EV/pull/105) 的三页结构，app3 现场复位、记录和 STOP 待核对。 |
| [#74 AN706](https://github.com/kazecode666/AXU5EV/issues/74) | T1–T6 的[配套候选](../../verification/experiment/an706_t6/README.md)，以及 R02 [F1–F5](../../verification/experiment/an706_board_feedback/20261209/nominal/README.md)和 R01 [Q1–Q8](../../verification/experiment/an706_board_feedback/20261209/qep/Q8_and_summary.md)的独立无功率实测 | 可按分阶段交付收尾。F1–F5 的 1137 个样本仅证实名义三相换算，Q1–Q8 证明反馈数字一致性。两套结果都不能代替 app3 的联合核对或精确电压、位移标定。 |
| [#83 采集归档](https://github.com/kazecode666/AXU5EV/issues/83) | [#84 原码、统计](../../verification/experiment/an706_board_feedback/20261208/README.md)、[五通道推导](../../verification/experiment/an706_board_feedback/20261208/nominal_gains.md)和[辅助电源观察](../../verification/experiment/an706_board_feedback/20261208/followup/README.md) | 建议按证据归档收尾。Ia 换线及移地同时发生，单项原因未知。CH5 电位来源及实测斜率、零偏另查，不把历史读数当零点。 |
| [#89 联合反馈](https://github.com/kazecode666/AXU5EV/issues/89) | [#90 R03_UNIFIED](../../verification/experiment/issue89/README.md)、[PWM 数字复核](../../verification/experiment/issue89/r1/README.md)和后来的 [E3 现场](https://github.com/kazecode666/AXU5EV/pull/106) | 可按准备工作收尾。E3 的 D26 灯态支持线圈动作，触点、六路实物边沿及驱动使能另验。保留 R03 本身的未测标记，不重排 E3 专项。 |
| [#93 PWM 与闭环](https://github.com/kazecode666/AXU5EV/issues/93) | [独立 PWM_TEST 与 T11](../../verification/experiment/issue93/README.md)、[MBDL4](../../verification/experiment/issue93/mbdl4/README.md)、[双核 E2](e2_dual_control.md)与 [E4-1](../../verification/experiment/e4/review1/README.md)已分开交付 | 保持开放。没有用 RTL 替代六路接入驱动器后的实测。主动测量、保护依据、接触器与驱动响应、对齐及功率运动须分别授权。app3 仅核对禁止态。 |

其余六项的跟踪方式如下。

- [#8](https://github.com/kazecode666/AXU5EV/issues/8) 保留[仿真 Send/Ready](issue8_manual_run.md)的 Dashboard 人工验收。[#64](https://github.com/kazecode666/AXU5EV/issues/64) 是独立论文任务，按[本地交付回复](https://github.com/kazecode666/AXU5EV/issues/64#issuecomment-7239324907)复审。
- [#70](https://github.com/kazecode666/AXU5EV/issues/70) 的[原 R03 零计数现象](real_qep_b6_4.md)和 R01 后续 QEP 结果须分开，旧单项根因未证实。[#80](https://github.com/kazecode666/AXU5EV/issues/80) 可按[初始理论和纯仿真](../../verification/experiment/issue80/README.md)限定收尾，1.9 kg 是线圈质量假设。
- [#82](https://github.com/kazecode666/AXU5EV/issues/82) 的首测准备及[后续归档](https://github.com/kazecode666/AXU5EV/issues/82#issuecomment-7545367317)可按历史范围复审，保留 Q6/Q8 共用 STOP 前诊断的说明。[#100](https://github.com/kazecode666/AXU5EV/issues/100) 与 [#101](https://github.com/kazecode666/AXU5EV/pull/101) 双轴底板独立推进。

## 分支与本机依赖

取 GitHub 的开放事项及 PR 正文、评论，结合 `git ls-remote --heads origin`、`git rev-list origin/main`、`git for-each-ref refs/heads`、`git worktree list --porcelain` 及各目录只读状态核对。以 `640c6dd` 的提交祖先关系判断合入情况。不同 SHA 可能有等价补丁，指针已被主线包含也不能证明该目录可移除。

| 分组 | 实际情况与建议 |
|---|---|
| 已被主线包含 | 78 个远端头中 69 个可从主线到达，含 main 自身。例见 [E4-1](https://github.com/kazecode666/AXU5EV/pull/107)、[E3](https://github.com/kazecode666/AXU5EV/pull/106)、[E2](https://github.com/kazecode666/AXU5EV/pull/103)。先扣除下表占用、历史证据和本机输出依赖，再由用户决定是否收尾。 |
| 三个开放 PR | `codex/t07-main-sync`、`codex/hw01-dual-axis-carrier`、`codex/e4-2-preparation` 均不在该主线内。分别按 T07、双轴和当前提交独立复审。 |
| 三条现场来源线 | [辅助电源](https://github.com/kazecode666/AXU5EV/tree/chatgpt/an706-e1-e3-diagnostics)、[名义电流](https://github.com/kazecode666/AXU5EV/tree/chatgpt/an706-f1-f5-field)、[QEP](https://github.com/kazecode666/AXU5EV/tree/chatgpt/an706-qep-field) 三条 `chatgpt/` 分支原头不在主线。与入库原件、哈希及缺测说明逐件核对后再决定归档。 |
| 其余三个远端头 | [V2.2 初稿](https://github.com/kazecode666/AXU5EV/tree/codex/issue71-studio-v22)、[整理任务书](https://github.com/kazecode666/AXU5EV/tree/codex/workspace-cleanup)、[早期路线](https://github.com/kazecode666/AXU5EV/tree/docs/aqm30-b2-first-experiment-roadmap-20261117) 仍有独立提交。对照 #73、#102、#47 核对，勿整体覆盖新版。 |
| 本地差异 | 74 个本地分支中有 26 个头不在主线内。22 个本地与同名远端指针不同，包含 main 和 T07。不能用同名远端状态推断本地工作已全部交付。 |

工作树共 11 个。下表省略分支前缀 `codex/`，用户目录下各工作树的公共前缀为 `C:/Users/lww/.codex/worktrees/`。

| 工作树 | 分支与依赖 |
|---|---|
| `D:/Project/AXU5EV` | `sim-layout-local`。独有提交、三份 SLX、本地原始记录及 `.runtime` 旧工程和本次 app3 的保存根。 |
| `t11/AXU5EV` | `e4-2-preparation`。#108 源码、Studio 桌面快捷方式的起始目录、离线验证。复审及入口迁移完成前必须保留。 |
| `D:/Project/AXU5EV-e2`、`D:/Project/AXU5EV-hw01` | `studio-scope-ui` 有本地差异，`hw01-dual-axis-carrier` 为 #101 专用。 |
| `axu5ev-main/AXU5EV` | `qep-field-history` 有本地差异。目录名不能用来推断已检出 main。 |
| `axu5ev-f1-f5/AXU5EV`、`axu5ev-qep-archive/AXU5EV` | `issue82-f1-f5-archive`、`issue82-qep-archive` 有主线不可达的本地提交。 |
| `axu5ev-issue70-qep/AXU5EV`、`axu5ev-issue71-studio/AXU5EV` | `issue70-real-qep`、`issue71-studio-v22-r1` 保留 QEP 专项及诊断初稿差异。 |
| `axu5ev-issue83/AXU5EV`、`axu5ev-issue85/AXU5EV` | `issue83-an706-feedback` 的头已在主线，`issue85-an706-r1` 仍有独立提交。先核本地缓存和冻结材料。 |
