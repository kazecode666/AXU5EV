# AXU5EV 当前交接

## PR #107 · E4-1 离线控制与无母线候选

[Draft #107](https://github.com/kazecode666/AXU5EV/pull/107) 在 `codex/e4-1-drive-control`，基线为 #106 合并点。使用现有 t11 工作树，保留原主目录的本地模型和原始记录。R5F 控制状态机、PL 同帧保护与显式退级、A53 双核转发和桌面 Studio 3 已接入。见[任务与实现提交](tasks/e4_1_drive_control.md)、[离线报告与回退](../verification/experiment/e4/README.md)、[成套清单](../verification/experiment/e4/review1/manifest.json)和 [E4-2 操作卡](../verification/experiment/e4/E4_2_ZH.md)。

[首轮六项修订与复核](../verification/experiment/e4/review1/README.md)已完成，当前默认包 `D:/Project/AXU5EV/.runtime/e4/d1/app2`，App `0x45344102`，`e4_schema=2`，原 `app1` 仅供整套回退。当前手动项 `MBDL4_E4_Manual`，`trip_ready=false`，禁驱动。离线对齐存在超速和卸流超时场景，尚不能据此放行台架。正式功率包 `NOT_GENERATED`。等待用户 Review，E4-2 至 E4-5 均未授权，实机 `NOT_RUN`。后续不得将模拟阈值、旧 XSA 或单项脉冲工程混入本套。

## PR #106 · E3 已合并

[#106](https://github.com/kazecode666/AXU5EV/pull/106) 已合入 [e44714d](https://github.com/kazecode666/AXU5EV/commit/e44714dbf12f3891cf4ec989c8b83a8effc8afe9)。现场以该 PR 正文最新记录为准，旧[操作卡](../verification/experiment/e3/CONTROL_ZH.md)和[离线验证](../verification/experiment/e3/STUDIO_P2.md)保留原时点结论。整口工程为 `MBDL4_E3_CONTROL_Manual`，专用短脉冲只在 E3 使用。

- 24 V 辅助供电，开共享缓冲后 ERRI 低、ERRU 高。人工 F_Reset 受理后逻辑恢复高、Fault_I 灭，重新开缓冲取得连续双高，STOP 后回禁止。初始锁存原因、外部复位边沿未定。
- RELCON 与 ENCON 均有逻辑进入及撤销，D26 灭亮灭支持继电器线圈驱动。触点实际动作、驱动允许状态及接入驱动板后的六路同步波形仍待独立确认。E3 未做主动 PWM、预充、带载或运动。
- 仅接 24 V 时 DC1+ 对母线负端约 11.9 V，关 24 V 后逐渐降至 0 V。表笔接触与灯态变化没有确定因果。功率接入前核实采样点、来源和反送电，R90 跨触点，继电器释放仍可能带电。原始记录导出、最终下电和新版 Studio 现场验收未由历史截图确认。

## Issue #91 · AX-03C T10 采样模型

从包含 PR #90 的 `93562f8` 分出开发分支。AD7606 默认入口与 AN9238 legacy 入口已拆分，五个预处理 MATLAB Function 改为基础模块。Simulink 和 XSim 对比 5,420 拍、195,120 个输出字，差异为 0。T10 板级布线后 WNS +1.219 ns、WHS +0.010 ns，外部硬禁止审计通过。冻结候选继续用于已安排的现场任务。T10 停在 Draft Review，实板为 `NOT_RUN`。 [验证报告、截图和复跑入口](../verification/experiment/issue91/README.md) · [Issue #91](https://github.com/kazecode666/AXU5EV/issues/91)

## Issue #89 · AN706 联合反馈

R03_UNIFIED 复用 R01 冻结位流及平台，独立 ELF 同时提供三相名义换算与 QEP。无母线联调先评审独立 RELCON 单项方案。实机和功率动作保持 NOT_RUN。[离线证据](../verification/experiment/issue89/README.md) · [现场操作准备](../firmware/r5/motor_control/FIRST_BOARD_AN706_UNIFIED_ZH.md)

## Issue #85 · AN706 名义换算与零偏准备

PR #86 的 R1 修订完成后交 ChatGPT R2 Review。F1/F5 已按 AN706 schema 2 核对，名义参数趋势可在 Studio 回看。无功率候选 R02_NOMINAL 复用 R01 硬件、A53 FSBL 和 PS 初始化，使用独立 R5 ELF 与启动项。E1～E4 原件已校验归档。现场 F1～F5 为 `NOT_RUN`，用户另行授权后执行。[交付和离线证据](reports/ax03c_an706_t8.md) · [F1～F5 中文操作说明](../firmware/r5/motor_control/FIRST_BOARD_AN706_NOMINAL_ZH.md)

## Issue #83 · AN706 Control R01 无功率原码首测

2026-12-08，使用 AN706 R01 完成 CH1–5 原码采集、GEM3 通信及记录。更换 Ia 跳线并移动公共 GND 后异常消失，单项根因待确认。四份原始记录、复算、统计和五路名义增益见[首板归档](../verification/experiment/an706_board_feedback/20261208/README.md)。实际斜率/极性、非零响应、三相自动零偏、QEP、IRQ→COMMIT 实测及功率控制仍待验收。用户已下电，保持修正后的接线和 R01 冻结成果。

## Issue #80 · AQM30-B2 初始 PI

按 1.9 kg 线圈质量假设复核 ξ/h 法，新增纯仿真可选 AQM30-B2，默认 AUM3。完成双向电流、速度、位置及速度限流恢复离线验证。末段 Ready 在低速纹波下间歇有效，实机测速与 ADC 延迟链待单独验证。[论文笔记 2.4 草稿](../docs/research/aqm30b2_section_2_4.md) · [验证报告及波形](../verification/experiment/issue80/README.md) · [结果索引](../verification/experiment/issue80/results.json)。实机候选冻结、功率硬禁止，生成和上板均为 `NOT_RUN`。

## Issue #74 · AX-03C AN706

PR77 R2 限定范围技术复审已通过并合入 main。T5 加入 AN706 R5F、GEM3 和 Studio 适配，保留 T4 定相控制链和功率硬禁止。T6 配套构建及实体板待后续阶段。[R2 复审](https://github.com/kazecode666/AXU5EV/pull/77#pullrequestreview-6209621119) · [T5 接口及回归](reports/ax03c_an706_t5.md)

PR #78 R1 修订增加 QEP 反馈资格与测速重建、五路物理量校准表单、已生效结果核对、诊断读回和值资格及 I_sum 记录。T6 在用户合并 T5 后开始。[PR #78](https://github.com/kazecode666/AXU5EV/pull/78) · [R1 验证和截图](../verification/experiment/an706_t5/r1/README.md)

PR #78 R3 最终复审通过，合并提交为 04039c5014383af3f9bd0cefe0bd5e817d96848d。T6 两套匹配候选及启动检查见[离线验收](../verification/experiment/an706_t6/README.md)和[中文现场步骤](../firmware/r5/motor_control/FIRST_BOARD_AN706_ZH.md)。上板、物理 ADC/QEP 和 R5F 实测留给获准后的分段现场验收。

PR #69、PR #75 和 PR #76 已合入 main。T1/T2 协议最晚成功相位为 P271（5.42 µs），规格内仿真激励最慢为 5.28 µs。T3 的统一模型及独立 AN706 HDL 已完成数值、定点、checkhdl 和生成 RTL 验证。[采集复审](https://github.com/kazecode666/AXU5EV/pull/75#pullrequestreview-6202362107) · [统一模型报告](reports/ax03c_an706_t3.md)

T4 独立板级 profile `AN706` 已接入 AD7606、生成预处理、PS 实时参考和 PWM。R1 分离无功率遥测与控制许可，完成 1024 帧零流标定回归，恢复 QEP Z 和独立编码器角，分路报告 ERRI/ERRU，并提供 schema 2 活动偏置、版本与启用位。联合仿真核对 P300 IRQ、P334 会合、P351 冻结、P667 结果、P2500 谷值、P2504 反馈以及 P4984 最晚 COMMIT。外部功率硬禁止，T5/T6 在 T4 复审后接续。实物电气、R5 截止实测和功率运动均为 `NOT_RUN`。[T4 PR #77](https://github.com/kazecode666/AXU5EV/pull/77) · [R1 接口、时序与回归](reports/ax03c_an706_t4_r1.md) · [T4 原始报告](reports/ax03c_an706_t4.md) · [T1/T2 报告](reports/ax03c_an706_t1_t2.md)

## Issue #42 · B6-1 REAL IO

REAL IO 当前准备入口为 `.runtime/experiment/final/GEM3_Control_REAL_IO_R03`，Vitis 启动项 `Motor_Control_GEM3_REAL_IO_NoPower_R03`。Studio 的 REAL 准备选择 R03。Vivado 的 REAL + dq 构建源采用含 PR61 P75.5 修复及 PR62 的 main `f077881ea203401cf01c29cd226c85160541559c`，复用模型 1.173 的生成 C 及既有生成 HDL。PR62 的专用时序记录编译选项仍用于 SELFTEST。旧 REAL R02 保留历史入口。

R03 的 Vivado 布线后 STA 为 WNS +1.742 ns、WHS +0.010 ns、WPWS +4.000 ns，时序失败端点及布线错误均为 0。J15 28 路和 J16 16 路管脚核对通过。Vitis 从该套 XSA 构建 R5 ELF 和 A53 FSBL，成套离线检查返回 `OFFLINE_STARTUP_CHECK_PASS`。REAL 联接 210,603 项断言、AXI 866 项断言、R5/Studio REAL 本机回环和 Studio 双 profile 准备检查均通过。[B6-1 离线验证索引](../verification/experiment/ax04b/real_r03_offline.json)

PR63 已获限定范围离线复审 **OFFLINE_SCOPED_PASS**，文档收尾待最终复审。实体启动、REAL IO、J15/J16 物理验收、完整 ALIGNMENT 及功率运动均为 `NOT_RUN`。现场操作待用户另行授权。[PR63 复审](https://github.com/kazecode666/AXU5EV/pull/63#pullrequestreview-6086302671) · [B6-1 任务书](https://github.com/kazecode666/AXU5EV/issues/42#issuecomment-7211202786)

获准后依次执行 A 开发板启动与 GEM3 回读、B J15 原码、C J16 电气检查与反馈。A 和 B 原码均保持 `CTRL_EN=0`。REAL CALIBRATE 可请求打开 U2 控制输出与 U3 反馈输入的共享缓冲，STOP 和复位清零。B 校准须 J16 完全空置，并具备真实零流、独立参考和两路实测 Q24 增益。C 经 U3 联调还须逐路电平核对、保持功率级和电机动力隔离、确认 J16 控制输出与 MBDL4 物理断开，仅接已验证反馈和公共地。缺实际增益时可做独立 VIO 电气检查，经 U3 联调暂缓。STOP 后核对请求和实际缓冲状态。六路外部 PWM、PWM_EN、RELCON、ENCON 继续硬禁止，ARM、START、SETPOINT、ALIGN_START 和 DRIVER_RESET 继续拒绝。[分段首板步骤](../firmware/r5/motor_control/FIRST_BOARD_REAL_R03_ZH.md)

## Issue #70 · B6-4 REAL IO QEP

本地趋势复读为 157 帧位置/速度有效且均为 0。R03 构建确认外部 ABZ 与 J16.12/.13/.14 的引脚约束。REAL 动态 XSim 646,794 项和 R5 host 在线场景 7/7 通过。已有 R03 位流套件保留，当前启动项复查显示 bitstreamFile 元数据与归档启动检查不同。沿 FPGA 输入、同步、计数、锁存帧和业务样本的第一处物理失配仍待现场定位。 R1 的现场入口为 `.runtime/qep/REAL_IO_QEP_DEBUG_R02`。它复用 R01 硬件和平台，只重建 R5 应用。通过默认路径启动检查，支持显式共享反馈使能和 STOP，无需零偏校准。ILA 与在线数据的动态同帧为 `PARTIAL`。调试候选 `.runtime/qep/REAL_IO_QEP_DEBUG_R01` 已通过布线后 STA、CDC、LTX 及配套 Vitis 启动检查。实板为 `NOT_RUN`。[排查报告](reports/real_qep_b6_4.md) · [离线结果](../verification/experiment/ax04b/real_qep_b6_4.json) · [ILA 调试指南](../firmware/r5/motor_control/FIRST_BOARD_REAL_QEP_DEBUG_ZH.md)

PR #73 合入后，[PR #72](https://github.com/kazecode666/AXU5EV/pull/72) 已同步 `main`，联合验证通过。Windows Studio 100% 与 125% 各 15/15，GEM3 C 回环 5/5。R02 默认路径启动检查通过，9 个已记录文件的 SHA-256 一致。Vivado、Vitis 和实板均为 `NOT_RUN`。[联合验证索引](../verification/experiment/ax04b/real_qep_b6_4.json)

## Issue #44 实时性测量

PR62 的 R02 候选 `.runtime/experiment/final/P61_TIMING_R02`（实测固件 `cb5ffee8c9453435ee75aada9008c4cb1a31b7d1`）复用 PR61 的 bit、LTX、XSA 和 A53 FSBL。Studio 的 SELFTEST 准备入口选择 R02，R01 保留。[启动、字段和现场步骤](../firmware/r5/motor_control/IRQ_TIMING_ZH.md) · [PR62](https://github.com/kazecode666/AXU5EV/pull/62)

2026-11-24，T3 A1 CURRENT、A2 SPEED、A3 POSITION 的 10 s 无主动 TCP 业务请求窗口均为稳定时序 **PASS**。共 300,000 个有效帧及下一 P0 采用，最大接受上界分别为 35.06、35.04、34.92 µs。保留了两次独立上电会话、历史累计 overrun 及完整 STOP 回读。Studio 初次启动布局错位和 Vitis Debug 断联已记录，待独立处理。[A 组报告](reports/irq_timing_r02_group_a_2026-11-24.md) · [A 组复审](https://github.com/kazecode666/AXU5EV/pull/62#pullrequestreview-6035154268)

2026-11-24，T3 B1 CURRENT、B2 SPEED、B3 POSITION 的真实 Studio 10 s Summary 均为稳定时序 **PASS**，共 300,000 个有效帧及下一 P0 采用。抓包确认 `sample` 各 93 次，`status` 10/10/9 次，零错误、超时和缺回复。最大接受上界 44.82/44.74/45.14 µs，保证余量 53.34/53.42/53.02 µs，各组 STOP 已核对。冻结 FOC/PWM 连续计数一致，独立 PWM 严格同帧证据在 A、B 均为 `PARTIAL`。两次先前 B1 尝试保留。[B 组报告](reports/irq_timing_r02_group_b_2026-11-24.md) · [B 组复审](https://github.com/kazecode666/AXU5EV/pull/62#pullrequestreview-6036264129)

2026-11-24，T3-C1 POSITION 零给定 60 s Summary 为稳定时序 **PASS**，600,000 个有效帧全部取得下一 P0 采用。试跑和正式抓包均确认单连接串行实测 100/10/10 Hz（sample/status/diagnostics），正式窗 7,200 次请求，零错误、超时、缺回复及抓包接口丢包。接受上界 46.82 µs，保证余量 51.34 µs。冻结 FOC/PWM 连续计数和独立 PWM 前后同帧端点均通过，已显式 STOP。C1 已复审，原始 pcapng 补充 9,128 条 TCP 逐请求清单与复算方法。[C1 报告](reports/irq_timing_r02_group_c_2026-11-24.md) · [C1 复审](https://github.com/kazecode666/AXU5EV/pull/62#pullrequestreview-6038365579) · [TCP 复算](../verification/experiment/ax04b/evidence/irq-timing-r02/C1/TCP_REASSEMBLY_ZH.md)

2026-11-24，T3-D 完成七个 25 ms Detail 独立窗口，共 1,750 帧。已核对 START、STOP、CLEAR/重新 ARM/START、内部 ALIGN_START、PI_RESET、ALIGN_RESET 和 DRIVER_RESET，以及每窗最终 STOP 的 IDLE、无故障、未 ARM 和 `CTRL_EN=0`。最大接受上界 47.14 µs，最小余量 51.02 µs。D2 再现 B1 型 STOP 取消，原始 `receipt_errors=1` 保留，前一参考已接受但在目标 P0 被预期取消，其他应采用参考均匹配。IRQ 内提交后安全重入与全局复位为 `NOT_RUN`。D 组已通过复审。[D 组报告](reports/irq_timing_r02_group_d_2026-11-24.md) · [实板索引](../verification/experiment/ax04b/irq_timing_board.json)

2026-11-25，ChatGPT 最终复审确认 T4 **SCOPED_PASS / READY_TO_MERGE**。稳定窗 1,200,000 有效/采用，最大接受上界 46.82 µs、最小余量 51.34 µs；D 单列 828 有效、827 采用、1 次预期 STOP 取消、922 转换/IDLE，最大上界 47.14 µs、余量 51.02 µs。D2 两次 REF_QUEUED 均为 0，取消由前后回执和 RTL 支持。A/B 独立 PWM 同帧端点 PARTIAL，C1 为 PASS。完整 ALIGNMENT、非零状态对齐复位、IRQ 内提交后安全重入、故障注入、全局复位、外部驱动复位、REAL IO 和功率运动未签核。形式化 WCET 未建立。限定范围无需补测，REAL IO 及功率验收另行跟踪。[T4 最终复审](https://github.com/kazecode666/AXU5EV/pull/62#pullrequestreview-6043508898) · [T4 综合验收报告](reports/irq_timing_r02_t4_2026-11-24.md) · [D 组复审](https://github.com/kazecode666/AXU5EV/pull/62#pullrequestreview-6038692701)

## Motor Control Studio

[Issue #71](https://github.com/kazecode666/AXU5EV/issues/71) 的 V2.2 经 [PR #73](https://github.com/kazecode666/AXU5EV/pull/73) R2 限定范围离线复审后，以 `b31d9321e9006a003282ffef9a37d0f1950236d4` 合入 `main`。V2.2 加入六组系统诊断及原始数据查看，增益暂存提示保留来源未验证，REAL 输出异常在诊断页首显示，另列内部 PWM 使用许可与同帧 FOC 参考值编号。实板与功率运动为 `NOT_RUN`。[R2 复审](https://github.com/kazecode666/AXU5EV/pull/73#pullrequestreview-6128238378) · [Windows 验证](../verification/experiment/motor_control_studio/issue71/README.md)

[Issue #67](https://github.com/kazecode666/AXU5EV/issues/67) 的 V2.1 [PR #68](https://github.com/kazecode666/AXU5EV/pull/68) 已获 R2 复审通过并合入 `main`。实现提交 `80e7eb45d01c7b1fdf5aa6836d8aedf84cf84103` 为四页浅色窗口加入七项常驻在线反馈、趋势 CSV 分页回看、记录视野 PNG、ADC 增益换算及手动诊断计数差值。R1 修订趋势 CSV 有效位校验、小窗口纵轴、dq 空图提示及底栏读数宽度。Windows 125% 下 Studio 回归 13/13 通过，首轮 GEM3 回环 4/4 通过，实板与功率运动为 `NOT_RUN`。[Windows 界面对照与验证记录](../verification/experiment/motor_control_studio/issue67/README.md) · [操作说明](../docs/MOTOR_CONTROL_STUDIO_ZH.md)

[Issue #65](https://github.com/kazecode666/AXU5EV/issues/65) 的 [PR #66](https://github.com/kazecode666/AXU5EV/pull/66) 已获 [ChatGPT R2 PASS](https://github.com/kazecode666/AXU5EV/pull/66#pullrequestreview-6101910647) 并合并至 main。Windows Studio 8/8 通过，含 tick 倒退后的游标、手动视野及统计检查。初版实现提交 `693283c0fcc8f07eee1552392058a2a068f3df1c` 在四页签和单 GEM3 worker 上优化了顶部运行状态、帧回执折叠和监视视野。实时及 Trace 页共用波形预设、点选游标、时基切换与有效样本统计；实时页可就地读取 ADC 标定快照。SELFTEST R02 / REAL R03 的准备入口沿用。Windows 原生界面与两套本机 C 回环已检查，新增界面的实板和功率运动为 `NOT_RUN`。操作见[中文说明](../docs/MOTOR_CONTROL_STUDIO_ZH.md)，截图与测试范围见[本次验证](../verification/experiment/motor_control_studio/issue65/README.md)。

[Issue #54](https://github.com/kazecode666/AXU5EV/issues/54) 在合并 PR #56 后接入 Windows 桌面。日常操作走 GEM3 TCP，连接后从固件读取实际 profile。实时曲线采用 10/20/60 秒视窗，PC 可独立保存约 10 Hz 趋势 CSV。可观察控制版本及帧回执、下载固件 Trace、回看 NDJSON 并导出 CSV。启动入口为 [start_motor_control_studio.ps1](../scripts/start_motor_control_studio.ps1)，操作和演示见 [Windows 使用说明](../docs/MOTOR_CONTROL_STUDIO_ZH.md)，离线结果见 [Studio 结果索引](../verification/experiment/motor_control_studio/results.json)。PR61 SELFTEST 已实测 Studio 停机、校准、选择和 ARM，随后断开 Studio 由 CLI 完成 CURRENT 观测与 STOP。功率运动为 `NOT_RUN`。

## GEM3 电机控制候选

[Issue #53](https://github.com/kazecode666/AXU5EV/issues/53) 整合 GEM3 与现有 R5 实机控制。应用身份 `0x41585205`，PL INTID 121 和 GEM3 INTID 95 共用一套 GIC。GEM IRQ 只屏蔽自身并置标志。GEM3 驱动和 TCP 在可抢占的前台运行，UART 仅输出少量启动信息。控制命令、有效性、回读和记录复用 #52 的在线 API。初版 `.runtime/experiment/final/GEM3_Control_SELFTEST_R01` 和 `.runtime/experiment/final/GEM3_Control_REAL_IO_R02` 均通过离线启动检查，按历史候选保留。

Studio 复用 [Python 客户端](../scripts/motor_control_client.py)与 [TCP 消息接口](../integration/r5_ethernet/MOTOR_CONTROL_GEM3_ZH.md)。[构建与无功率首运行](../firmware/r5/motor_control/FIRST_RUN_GEM3_ZH.md) · [结果索引](../verification/experiment/motor_control_gem3/results.json) · [验证报告](reports/motor_control_gem3.md)。

[#60](https://github.com/kazecode666/AXU5EV/issues/60) 的旧 R01 在 CURRENT 中出现 FOC 捕获无效、`lock_blocked=1` 和内部 PWM 未采用。[PR #61](https://github.com/kazecode666/AXU5EV/pull/61) 在 P75.5 寄存资格丢失判定，独立候选 `.runtime/experiment/final/GEM3_Control_SELFTEST_P61_R01` 已通过实体 JTAG Debug、手动加载 PR61 bit、GEM3 无功率零给定 CURRENT A/B/C 和显式 STOP。B/C 的 `groups=0xF`、`capture_valid=1`、`lock_blocked=0`，PWM 采用回执一致。旧 bit 的 4 ns 物理脉冲仍未经直接观测。REAL、#44 WCET 和功率运动为 `NOT_RUN`。[实板证据与范围](reports/motor_control_gem3.md#pr61-无功率-current-实板验收)

## AX-05A 在线接口候选

[Issue #52](https://github.com/kazecode666/AXU5EV/issues/52) 复用 AX-04B 实机控制路径。串口候选的在线 API schema 1 使用应用身份 `0x41585204`、R5 模型/C 1.173 和 FOC 模型 1.30。业务与诊断数据由前台按需读，PS 和 PL 结果按采样 ID 与 tick 匹配，命令回执区分所选、模型处理、COMMIT 接受及 P0 采用。GEM3 候选复用这套 API。见[信号和操作合同](../integration/ps_pl/AX05A_ONLINE_ZH.md)、[离线结果](../verification/experiment/ax05a/results.json)和[候选报告](reports/ax05a_online_interface.md)。

串口候选为 `.runtime/experiment/ax04b/selftest_ax05a_03` 和 `.runtime/experiment/ax04b/real_ax05a_03`。两套 R5 ELF 均基于 Ready 修复提交 `19e3b59` 重建并通过离线启动检查，各自使用本目录内的 bit/ltx/XSA、R5 ELF、A53 FSBL 与 `ax04b_realtime_manual`。PL 产物逐文件核对后从同 profile 的 `*_ax05a_02/hardware` 复用。`*_ax05a_02` 的 R5 ELF 是修复前固件，按历史候选保留。

板内 SELFTEST、实际 ARM 执行／IRQ→COMMIT 负担、持续记录率、REAL IO、功率运动和动态 SDF 均为 `NOT_RUN`。REAL 保持硬禁止。下方 AX-04B R1 记录保留对应旧候选及现场验收入口。

## AX-04B R1 基线

更新于 2026-11-21。[PR46](https://github.com/kazecode666/AXU5EV/pull/46) 的独立实机模型与双入口由 [PR47](https://github.com/kazecode666/AXU5EV/pull/47) 带入主线。[PR48](https://github.com/kazecode666/AXU5EV/pull/48) 已合并并提供 AX-04B R1 实时控制候选。[PR49](https://github.com/kazecode666/AXU5EV/pull/49) 已合并并提供独立的 J16 静态 VIO 测试。各阶段原验收、报告和失败证据见[历史交接](HANDOFF_HISTORY_2026-10-31.md)。

## 当前模型与部署候选

| 用途 | 来源与入口 |
| --- | --- |
| 纯仿真 | [START_SIMULATION.m](../simulation/START_SIMULATION.m) · [仿真参数](../simulation/closed_loop/parameters/init_AXU5EV.m)。`START_HERE.m` 为兼容转发。 |
| 实验模型查看 | [START_EXPERIMENT.m](../simulation/START_EXPERIMENT.m) · [AXU5EV_Motor_Control_System.slx](../simulation/experiment/AXU5EV_Motor_Control_System.slx) · [参数映射](../simulation/experiment/parameters/axu5ev_experiment_parameters.m) · [白盒说明](../docs/AXU5EV_EXPERIMENT_WHITEBOX_ZH.md)。 |
| MBDL4_CONTROL 正式生成 | [日常参数](../simulation/MotorControl/init_params.m) · [generate_motor](../simulation/MotorControl/generate_motor.m) 使用 R5 主模型和 [Motor_PL](../simulation/MotorControl/Motor_PL.slx) · [独立保护配置与构建](../simulation/MotorControl/README.md)（默认禁止功率启动） |
| R1 SELFTEST | `.runtime/experiment/ax04b/selftest_r1_02`，使用内部合成 ADC/ABZ。复用 `selftest_02/hardware` 的已布线 PL 成果。 |
| R1 REAL | `.runtime/experiment/ax04b/real_r1_02`，用于真实输入和禁止态核对。复用 `real_02/hardware` 的已布线 PL 成果。 |
| R1 构建与启动 | 两候选均使用模型 1.173 的 [R5 生成 C](../generated/experiment/ax04b_r1_01/r5)、应用 `ax04b_realtime`、身份 `0x41585203`、启动项 `ax04b_realtime_manual`。按[首运行指南](../firmware/r5/motor_control/FIRST_RUN_AX04B_ZH.md)配套使用 bit、ltx、XSA、R5 ELF、A53 FSBL 和启动项。 |

现行证据见 [AX-04B results.json](../verification/experiment/ax04b/results.json) 的 `current_revision`、`r1_review` 和[交付报告](reports/ax04b_hardware_binding.md)。`*_02/vitis` 中的旧 ELF（`0x41585201`）和 R1 中间试编译版本（`0x41585202`）按历史候选保存。

## 已交付与尚待验收

- **离线 R5/PL。** B1～B4 已实现冻结反馈、定相电平 IRQ、精确 ACK、下一 P0 原子参考、FOC/PWM 接入和 GIC/MMIO 调度。匹配 PL 候选已有 RTL、布线 STA 和引脚设计核对，R1 R5 ELF 已完成目标构建和文件启动检查。R1 主机验证覆盖阈值和停止恢复，定向验证含复现的旧反例。停止恢复依次确认 CLEAR、确认 ARM，再发一次显式 Start。见[交付报告](reports/ax04b_hardware_binding.md)及[实时帧与时序表](../integration/ps_pl/AX04B_INTERFACE.md)。
- **R1 现场。** `BOARD_SELFTEST`、`ARM_EXECUTION`、`IRQ_COMMIT_LATENCY_MEASUREMENT`、`REAL_IO`、`POWER_MOTION` 均为 `NOT_RUN`。REAL 的六路物理门极、PWM 缓冲使能及 RELCON/ENCON 硬禁止，当前应用拒绝 REAL ARM。PR24 的回放时间和 PR41 冻结候选的 PWM 局部 SDF 各适用于其原场景。当前 IRQ→COMMIT 窗口仍须 ARM 实测，完整动态 SDF 未纳入本轮验证。
- **J16 独立静态验证。** PR49 的构建记录保存了当时的 `NOT_RUN`。随后用户报告 J1 自行焊接并插合 J16，完成 9 路输出和 QEPA 一路反馈的空载静态验证。QEPB、QEPZ、ERRI、ERRU 的外部高电平逐路输入、动态 PWM/死区、驱动器负载和电机运动仍待验证。见[独立 VIO 工程](../hardware/axu5ev/j16_level_test/README.md)及[J16 首板实测记录](https://github.com/kazecode666/J16-MBDL4-Module/blob/main/docs/writing/interface_board_static_test_record.md)。

## 下一阶段入口

- [#42 AQM 实机集成](https://github.com/kazecode666/AXU5EV/issues/42)跟踪物理标定、未确认的机械参数和现场验收。实机模型采用 AQM30-B2 Parallel 候选参数，实际 ADC 零偏/增益/极性、编码器尺度与方向、运动总质量及外环候选值的适用性仍需现场证据。
- [#44 IRQ→COMMIT 实板时延](https://github.com/kazecode666/AXU5EV/issues/44)归档 R02 无功率 SELFTEST 的 ARM 实测、目标帧验收与限定范围签核。
- B5 SELFTEST 的限定验收已归档。B6 REAL 按 [R03 分段首板步骤](../firmware/r5/motor_control/FIRST_BOARD_REAL_R03_ZH.md)推进。现场操作和功率运动分别授权。
