# PR #120 第 9 节 · 第二轮复审整改

[kazecode666/AXU5EV #120](https://github.com/kazecode666/AXU5EV/pull/120) · `codex/e4-speed-tuning-position-kp` · 基线 `0911a42` · [首轮记录](../r1/README.md) · [验证摘录](validation.txt) · [复测卡](../CARD.md)

**四项离线验收通过，实机 NOT_RUN。** 变更限于软限行记忆、Studio 参数归属及就绪时序、dq 来源核对和正式开录的事件基线。沿用既定调参范围、默认值、保护、电流 PI 和运行流程。PL、固件卸流逻辑、通信结构和采样周期不变。

## P2-1 · 速度拍之间的限行

[模型](../../../../../simulation/experiment/AXU5EV_Motor_Control_System.slx)及 [ERT](../../../../../generated/experiment/e4_04/generation.json) 提交 `3ed24bd`。原 10 kHz Travel_Safety_Manager 用一个布尔量记下实际向外限行。1 kHz SpeedTerms 在下一速度拍消费该标志，仅取消同方向、尚未触发的候选。保持本拍限行检查、已启动后的退坡与新方向起步语义。内部 TuningAndMode 第 5 个输入为第 10 个元素，外部参数仍为 6 项。

[双向逐拍 SIL](soft.csv) 的 `frame` 单位是 0.1 ms。`r_safe` 为当前安全给定，`r_speed` 为速度拍保持值。`armed` 是 ERT 内部状态，`blocked` 对旧版用 −1 标记无此字段。`starts` 在测试适配器中按速度拍 F 从零转非零计数，与固件补偿计数口径一致。每组实际执行 3050 个 IRQ，表中摘录关键帧。

| 相对帧 | 位置 mm | r_safe mm/s | 新版候选 / 限行记忆 | 原版 F / 次数 | 新版 F / 次数 |
|---|---|---|---|---|---|
| 10 | ±109.999 | ±0.10 | 1 / 0 | 0 / 0 | 0 / 0 |
| 12～16 | ±110.000 | 0 | 1 / 1 | 0 / 0 | 0 / 0 |
| 17 | ±109.999 | ±0.01 | 1 / 1 | 0 / 0 | 0 / 0 |
| 20 | ±109.999 | ±0.04 | 0 / 0 | 0 / 0 | 0 / 0 |
| 70 | ±109.999 | ±0.54 | 0 / 0 | ±0.005 / 1 | 0 / 0 |
| 990 | ±109.999 | ±5.00 | 0 / 0 | ±0.10 / 1 | 0 / 0 |

正负方向的 1 ms 限行仍为 0 次。无限行正常起步达 ±0.10 A，回零退出，反向新指令产生独立的一次起步。默认回放对 e4_03 共 10000 × 55 一致。复用 [r1 用例](../r1/review_sil.py)得到的 136 行与原证据逐字节一致，包括硬复位再使能和正常反算。该脚本保留首轮版本标签，本轮实际运行的是新生成的 1.183。

## P2-3 · 参数归属和控制拍

Studio 提交 `414148d`。切目录只刷新两组设置键，保留当前读回、草稿和已检查状态。保持同机、目标、指纹和兼容版本隔离。目录 A 和 B 在此处指实验根目录。

| 实验 | 审查版 | 整改后 |
|---|---|---|
| A 中采用 D、位置 4，连接中改到 B 并确认新值 | 两组仍写 A，B 无记录 | 切换本身 0 条调参命令。A 保留原值，B 保存 0.035 / 0.15 / 0.60 / 开 / 0.10 和位置 5.5 |
| 两目录分别重建控制器与 Qt 进程 | 旧键无法分别恢复 | A 发 34 / 35 各一次，采用 tick 7215000 / 8065000。B 各一次，8315000 / 9165000。未提交草稿未带入 |
| 诊断 tick / 采样号 1410000 / 141000，环路 1415000 / 141500 | 自动、手动均待反馈，下一帧对齐才发 | 自动、手动分别验收，均在错位帧发 34 / 35 各一次。对齐后不重发，实际采用 tick 1465000 / 1665000，读回 D、位置 4 |

[旧版隔离复现](prior.json)使用 `0911a42` 的目录和调参模块，配套识别沿用本轮夹具。[目录切换与冷启动](roots.json)走 Qt 和 localhost 双核回环。[错位与边界](slots.json)组合相邻两次真实夹具读回，调用同一 Qt 组件，命令直接送到双核 C 入口。仅放行诊断恰落后一个基础拍且 tick / 采样号同时相差 5000 / 500。正常窗口 0～10 个基础拍也要核对采样号。相差两拍、ID 不符、跨启动、无效反馈和过期数据均未触发写入。此例外不用于 dq。另验[普通重连、六位小数及分组恢复默认](restore.json)和丢回执。

## P2-4 · PAUSE 与 dq

[普通回零至 PAUSE 完成六帧](pause.csv)逐拍对照。两次测试均用本轮双核 C 夹具，除了 Studio 的 `dq_match`，各列完全相同。`source` 表示速度拍来源，P0 实际来源需结合 `adopted_mode` 和 `adopted_revision`。第 2 拍采用版本已归零，尽管 iq_ref 仍约 0.1192 A，匹配已撤销。第 3 拍 tick 262735000，旧 q 为 0.1192 A，iq_ref=0，原始 iq=0.116128 A，匹配由 1 变 0。PWM 关闭后无有效 dq 的列留空。逐帧核对记录、回看和 CSV。

[静止编码器回环](dq.json)中手动 0.30 A 为 0，速度 q=0.8191 A 和位置保持 q=0 均为 1。[HALT](irq.csv)仍保持使能和 0.05395 A，PAUSE 下使能。未按 q 与 iq 数值是否相等判断。

## P3-1 · 异步开录

[事件、初值与跳转](record.json) · [实际导出的关键列](history.csv)。沿用同一 Capture 的开始方法，在文件就绪回调同步刷新时刻、参数快照及事件基线。测试用实际 Qt 按钮、异步 reserve 和趋势归档。只在测试中控制后台文件准备及回调先后顺序。

- 旧版点击时速度版本 0，准备期间 tick 15465000 已采用 D，首行误标「速度环 #1」。新版 D 在 17665000 采用，正式开录基线为 18210000 / v1，首行无重复。
- 第二段在 28660000 正式开始，A 于 29765000 采用，首行 30310000 只标「速度环 #2」一次，波形提示、历史定位和 CSV 一致。
- 另验同次启动 D 触发补偿、关补偿再录 A，第二段无旧调参或补偿标记。P3-2 的 STOP、故障、失联和正常退出计数均为 1 / 1。P2-2 的未采用撤销与已采用保留用例通过。

## 生成、版本和回退

[本次清单](manifest.json) · [回退清单](../../review119/manifest.json) · [配套和桌面入口实查](validation.txt)。审查模型 1.181。工作树已有 1.182 顶层排版，改动前分别备份，保留所有顶层块位置及走线。MATLAB MCP 保存为 1.183，调用第 5 节生成入口，临时封存和校验后更新 e4_04、package23、app23。原模型更新时的 runtime_y 初始值告警仍在。模型 / MEX 14500 帧最大绝对差 8.273×10⁻¹²。新旧生成源分别核对 25/25 与 22/22。

本机根目录为 `D:/Project/AXU5EV/.runtime/e4/d6/`。新旧均使用现有 BIT、XSA、LTX、FSBL、PL 摘要 968149401，冻结 params.json 完全一致。双核身份、启动配置与 Studio 必须成套，当前和回退清单各 26/26。

| 项 | 当前 | 回退 |
|---|---|---|
| 模型 / 包 | 1.183 / e4_04 / package23 | [1.179](https://github.com/kazecode666/AXU5EV/blob/d55fa75dada4bc8f62b939d494a42b9dacf6b1dc/simulation/experiment/AXU5EV_Motor_Control_System.slx) / e4_03 / package |
| 双核提交 | `3ed24bdfbbac4ee66c3cdd5f66e02a2edb27492f` | `53cdaa9f03974b63a6258ed91cf9253118076722` |
| A53 | `app23/network/build/network.elf` | `app22/network/build/network.elf` |
| R5F | `app23/control/build/control.elf` | `app22/control/build/control.elf` |
| 启动 | `app23/network/_ide/launch.json` | `app22/network/_ide/launch.json` |
| Studio | 桌面 `Motor Control Studio.lnk` → t11，schema 9，指纹 `5070a817…` | `../app22-studio-d55fa75/Motor Control Studio app22.lnk`，schema 8，`bbe2f676…` |

两版均有 `MBDL4_E4_Unified_Auto` 和 `MBDL4_E4_Unified_Manual`。审查版软件独立存于 `app23.0911a42` 和 `package23.0911a42`，归档清单也通过 26 项核对。板端启动、实机回退、实际断电与带载、ARM 耗时均 `NOT_RUN`。未重跑综合和布局布线。

## 复核命令

MATLAB MCP 在实机源加载并更新后运行 `axu5ev_experiment_generate_control(fullfile(W,'ert_work'),fullfile(W,'r5'))`。将本目录上级加入 MATLAB 路径后运行 `compare_model(W)`。本次 W 为 `.runtime/pr120r2/run`。用 `scripts/e4_params.py` 的 import-ert、restage、verify 入口核对。Vitis 2026.1 离线构建沿用 `verification/experiment/e4/firmware.ps1`，保留已核对的工作区及冻结原件。

在仓库根使用可用的 GCC 和 Studio venv。`E4_TEST_PENDING` 按原工程指向 P3 只读输入。SIL 输出选未占用的本地目录。下列 27 项 unittest 分四批执行。

```powershell
$e = 'verification/experiment/e4/review120'
$d6 = 'D:/Project/AXU5EV/.runtime/e4/d6'
$env:E4_PACKAGE = "$d6/package23"
$env:PYTHONPATH = 'tests;.'
$env:QT_QPA_PLATFORM = 'offscreen'
python "$e/r2/soft_limit.py" .runtime/verify_r2_soft --cc gcc
python "$e/r1/review_sil.py" .runtime/verify_r2_reset --cc gcc
python "$e/sil.py" .runtime/pr120r2/run --cc gcc --baseline-only
python scripts/check_a53_ro.py --e4 $d6 app23
python -m unittest test_e4_review.Review.test_feedback_slot
python -m unittest test_e4_review.Review.test_directories
python -m unittest test_e4_review.Review.test_recording_start
python -m unittest test_e4_loops test_e42_flow.Flow.test_servo test_e4_handshake.Handshake.test_tuning_lost_receipt test_e4_handshake.Handshake.test_app22_rollback test_e4_review.Review.test_restore test_e4_review.Review.test_events test_e4_review.Review.test_interrupt test_e4_review.Review.test_restore_policy test_e42_stop test_e44_markers
```

[软限行 SIL](soft_limit.py) · [双核及会话用例](../../../../../tests/test_e4_review.py) · [Qt 子进程](../../../../../tests/e4_restore_client.py) · [PAUSE 逐帧断言](../../../../../tests/test_e4_loops.py)
