# PR #120 第 11 节 · 第四轮离线复核

[kazecode666/AXU5EV #120](https://github.com/kazecode666/AXU5EV/pull/120) · `codex/e4-speed-tuning-position-kp` · [审查基线 a3677b8](https://github.com/kazecode666/AXU5EV/commit/a3677b8b430b09e7d78bf54d5e8404ac79ee0b8c) · [第三轮证据](../r3/README.md) · [验证摘录](validation.txt) · [复测卡](../CARD.md)

本轮仅处理同拍换向和 STOP 后参数保存。以下结果来自主机，实机 **NOT_RUN**。

## P2-1　同一速度拍换向与限行

[模型源](../../../../../simulation/experiment/AXU5EV_Motor_Control_System.slx)和 [ERT](../../../../../generated/experiment/e4_04/generation.json)对应 `26c8b01`。通过 MATLAB MCP 将实机源从 1.184 更新到 1.185。SpeedTerms 只改一处条件。当前拍斜坡被截断时，只有斜坡与目标同向才据此撤销候选。跨拍继续使用已有的有方向限行记忆。目标换向仍撤出旧 F，向内给定仍须满足原 `d*r>0.5` 才启动，软限行输出、硬行程和退坡规则均未修改。模型排版、参数值及外部接口不变。

[相同输入的两版 IRQ 回放](reversal.py) · [关键拍 CSV](reversal.csv) · [模型 / 新 MEX 对照](compare_reversal.m)

D 组为 0.03 / 0.15 / 0.60 / 开 / 0.10 A。控制拍 0.1 ms，第 0 拍为速度拍。第 1～999 拍给定 ±5 mm/s，第 1000 拍改为 ∓5。位置从 ±109.999 mm 在指定拍变为 ±110.000 mm 并保持。每组执行 3000 个 IRQ，含 999 个前置拍。

| 侧别 | 首个触限拍 | 1.184 反向峰值 A / 次数 | 1.185 反向峰值 A / 次数 | 新版反向首拍 | 首拍有效 r，mm/s |
|---|---|---|---|---|---|
| 正 | 999 | −0.10 / 1 | −0.10 / 1 | 1050 | −0.51 |
| 正 | 1000 | 0 / 0 | −0.10 / 1 | 1050 | −0.5000000000000002 |
| 正 | 1001 | −0.10 / 1 | −0.10 / 1 | 1060 | −0.59 |
| 负 | 999 | +0.10 / 1 | +0.10 / 1 | 1050 | +0.51 |
| 负 | 1000 | 0 / 0 | +0.10 / 1 | 1050 | +0.5000000000000002 |
| 负 | 1001 | +0.10 / 1 | +0.10 / 1 | 1060 | +0.59 |

以正侧第 1000 拍首次触限为例。方向为速度环持有的目标方向，次数按速度拍 F 从零转非零统计。

| 拍 | 目标 | 限行前 r | 限行后 r | 方向 | armed | F A | 反向次数 |
|---|---|---|---|---|---|---|---|
| 999 | +5 | +5 | +5 | +1 | 1 | +0.10 | 0 |
| 1000 | −5 | +4.99 | 0 | −1 | 1 | 0 | 0 |
| 1001 | −5 | −0.01 | −0.01 | −1 | 1 | 0 | 0 |
| 1050 | −5 | −0.5000000000000002 | −0.5000000000000002 | −1 | 1 | −0.005 | 1 |
| 1240 | −5 | −2.40 | −2.40 | −1 | 1 | −0.10 | 1 |

`pre_limit_r` 是生成函数的局部量。测试适配器根据上一拍实际安全输出及原斜坡步长 ±0.01 mm/s 计算，逐拍核对未限行时与输出一致、限行时输出为零。其余状态直接取自生成代码。CSV 保留浮点值。第 1050 拍同拍组的幅值略大于 0.5，按原严格比较启动。晚一拍组当时仅为 0.49，F 保持 0。提前一拍组在第 999 拍先限制 r，F 保持上一速度拍的值到第 1000 拍，届时撤出旧 F。

6 组 SLX 与 MEX 共 18000 拍、每拍 14 个环路观测量，最大绝对差为 0。通用 14500 帧最大绝对差 8.273×10⁻¹²。e4_03 默认回放 10000 × 55 一致。r3 原 24 组同向限行、重复给定和正常起步等 648 行，以及 r1 退坡、退出、复位等 136 行与原 CSV 分别逐字节相同。两个历史脚本仍打印原版本标签，本轮实际读取新生成的 e4_04。

## P2-3　STOP 回执与采用回读之间的保存

[Studio](../../../../../scripts/motor_control_studio/loop_tuning.py)对应 `c3ad840`。[测试](../../../../../tests/test_e4_review.py)及同拍换向用例对应 `28ef289`。[两版 STOP 数据](stop.json) · [双核撤销回归](interrupt.csv) · [目录和重连](roots.json) · [单拍错位](slots.json)

STOP 仍沿原路径立即执行。收到 STOP 回执时，调参组件解除等待并刷新按钮，分组用 `recheck` 留下已受理操作的核对信息。仅排队的操作不进入 STOP 核对。首次实际读回按提交目录键、双核启动身份、组、请求号和版本核对，通过后保存实际采用值。读回仍为旧版本时清除核对信息。原断线丢回执路径保留。没有新增查询、延时、重发、联锁或停机判据。

测试在隔离 QSettings 中先采用 D 组和位置 4，再通过 Qt 的两个「恢复构建默认值」按钮提交。使用主机双核 C 入口生成调参和 STOP 回执，交给 Studio 的 `on_event`，独立控制 IRQ 推进及首次样本交给界面的时点。模拟冷启动时重新加载双核 DLL 并重新绑定调参组件。原速度请求为 #1 v1，位置为 #2 v1。两组恢复默认值受理回执分别为 **#3 v2、#4 v2**。速度默认组为 0.03 / 0.05 / 0.20 / 关 / 0，位置默认值为 5。

| STOP 时点 | STOP 后速度 / 位置读回 | 1.184 配套所存速度 / 位置 | 新版所存速度 / 位置 | 新版冷启动次数 34 / 35 |
|---|---|---|---|---|
| 两组采用前 | #1 v1 / #2 v1 | D / 4 | D / 4 | 1 / 1 |
| 两组已采用，首次回读前 | #3 v2 / #4 v2 | D / 4 | 默认 / 5 | 0 / 0 |
| 正常回读后 | #3 v2 / #4 v2 | 默认 / 5 | 默认 / 5 | 0 / 0 |
| 仅速度已采用，首次回读前 | #3 v2 / #2 v1 | D / 4 | 默认 / 4 | 0 / 1 |

四种时序的受理与采用版本在修复前后相同。原版第二、四行冷启动都重新下发 34、35。新版在读回前保留原记录，读取匹配版本后才更新。速度和位置互不代写。仅排队、请求号不符、版本不符、目录变化和启动身份变化均未覆盖旧值。

切目录和丢回执两个 TCP 用例初次在 Qt offscreen 下未在时限内取得有效反馈。改用 Qt minimal 单独复跑均通过，保留原超时和反馈检查。丢回执复跑时给 An706Panel.begin 加了临时计时日志，原调用照常执行，请求反馈时样本年龄为 0.427 s。A → B → A 后执行普通重连，界面读回 B 的 0.035 / 5.5，A 的 0.030 / 4 与 B 的存储各自不变，新增调参命令为 0。分别冷启动 A、B 时各发 34、35 一次。丢回执后重连确认速度 Kp 为 0.019875，未重发。app22 配套和 STOP 回归通过。

## 配套与回退

构建使用 Vitis 2026.1，根目录 `D:/Project/AXU5EV/.runtime/e4/d6/`。[当前清单](manifest.json)与[回退清单](../../review119/manifest.json)各 26 项匹配，包内各 45 项匹配，生成输入当前 25 项、回退 22 项全部匹配。审查版软件另存为 `app23.a3677b8` 和 `package23.a3677b8`，26 项清单与 r3 一致。既有 PL 摘要 968149401，冻结参数、BIT、XSA、FSBL 不变。未重新执行综合及布局布线。

| 项 | 当前 | 回退 |
|---|---|---|
| 模型与参数 | 1.185 / e4_04 / package23 | 1.179 / e4_03 / package |
| 双核提交 | `26c8b016eb09ae2b6bd8dc4fc4d87ab499b5e897` | `53cdaa9f03974b63a6258ed91cf9253118076722` |
| R5F | app23/control/build/control.elf | app22/control/build/control.elf |
| A53 | app23/network/build/network.elf | app22/network/build/network.elf |
| 启动 | app23/network/_ide/launch.json | app22/network/_ide/launch.json |
| Studio | 桌面 Motor Control Studio.lnk，schema 9，b1341ecd… | ../app22-studio-d55fa75/Motor Control Studio app22.lnk，schema 8，bbe2f676… |

已核对 MBDL4_E4_Unified_Auto、MBDL4_E4_Unified_Manual 和两套快捷方式的实际工作目录、Python 模块与指纹。完整 SHA-256 见[核对记录](validation.txt)。没有改变 PI、限幅、整定范围、保护、启停与通信流程。原模型 `runtime_y` 初值告警仍在，使用默认零值。板端启动、真实断电恢复、实机回退、ARM 耗时与运动均为 **NOT_RUN**。未接板、未上电、未下载、未合并。

## 复核命令

MATLAB MCP 在实机源已加载、实验工程脚本、review120 和 r4 目录在路径上时执行。W 为独立绝对路径，本轮为 `.runtime/pr120r4/run`。再次生成选用新目录。

```matlab
axu5ev_experiment_generate_control(fullfile(W,'ert_work'),fullfile(W,'r5'))
addpath(fullfile(W,'ert_work'))
compare_model(W)
compare_reversal(W)
```

沿用 `scripts/e4_params.py` 的 import-ert、restage、verify 和 `verification/experiment/e4/firmware.ps1` 的 app23 离线构建入口。已核实 15 个导出的 C 和头文件与生成目录逐字节一致。以下从仓库根目录用 Studio venv、GCC 和既有 E4_TEST_PENDING 只读输入复核。重复验证时为各 SIL 输出目录选用未占用的新路径。

```powershell
$e = 'verification/experiment/e4/review120'
$d6 = 'D:/Project/AXU5EV/.runtime/e4/d6'
$env:E4_PACKAGE = "$d6/package23"
$env:PYTHONPATH = 'tests;.'
$env:QT_QPA_PLATFORM = 'offscreen'
python "$e/r4/reversal.py" .runtime/verify_r4_reverse --cc gcc
python "$e/r3/soft_limit.py" .runtime/verify_r4_soft --cc gcc
python "$e/r1/review_sil.py" .runtime/verify_r4_exit --cc gcc
python "$e/sil.py" .runtime/pr120r4/run --baseline-only --cc gcc
python -m unittest test_e4_review.Review.test_stop_readback test_e4_review.Review.test_restore_policy test_e4_review.Review.test_interrupt test_e4_review.Review.test_feedback_slot
python -m unittest test_e4_handshake.Handshake.test_app22_rollback
$env:QT_QPA_PLATFORM = 'minimal'
python -m unittest test_e4_review.Review.test_directories
python -m unittest test_e4_handshake.Handshake.test_tuning_lost_receipt
python scripts/e4_params.py verify "$d6/package23"
python scripts/check_a53_ro.py --e4 $d6 app23
```
