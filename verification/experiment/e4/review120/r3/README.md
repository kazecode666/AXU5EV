# PR #120 · 第 10 节第三轮离线验收

[kazecode666/AXU5EV #120](https://github.com/kazecode666/AXU5EV/pull/120) · `codex/e4-speed-tuning-position-kp` · 审查基线 `7ad70da` · [上轮原始证据](../r2/README.md) · [验证摘录](validation.txt) · [复测卡](../CARD.md)

两项 P2 离线通过。板端、实际断电及带载验证均为 **NOT_RUN**。构建默认、整定范围、保护、行程边界、PI、软硬件接口与 PL 沿用原版本。

## P2-1　起步前的限行记忆

[实机模型源](../../../../../simulation/experiment/AXU5EV_Motor_Control_System.slx)和 [ERT 封存](../../../../../generated/experiment/e4_04/generation.json)对应 `0e18cec`。10 kHz 的 Travel_Safety_Manager 用原有 blocked 记录限行方向。速度拍消费后清零，限行前给定回零也清零。SpeedTerms 在首次建立和后续检查候选时共用同一条规则。尚未注入、且限行方向与目标相同才据此撤销候选。现拍限行仍由原逻辑处理。既有补偿的退坡和退出不变。

[逐拍 SIL](soft_limit.py)通过同一 IRQ 适配器比较 7ad70da 的 1.183 和本次 1.184。D 组，Kp 0.03、Ki 0.15、L 0.60 A、起步补偿 0.10 A。每组执行 3050 个 IRQ，[关键拍 CSV](soft.csv)保留 24 组共 648 行。每拍 0.1 ms，j=0 是速度拍。r_safe 是安全给定，r_speed 是速度拍快照。blocked 和 armed 取执行后的 ERT 状态，旧版 blocked 为布尔量，新版为方向。测试适配器按速度拍 F 从零到非零统计启动次数。

| 相对拍 | 目标 mm/s | 位置 mm | r_safe mm/s | 新版 blocked / armed | 旧版 F A / 次数 | 新版 F A / 次数 |
|---|---|---|---|---|---|---|
| 1 | ±5 | ±109.999 | ±0.01 | 0 / 0 | 0 / 0 | 0 / 0 |
| 2～6 | ±5 | ±110.000 | 0 | ±1 / 0 | 0 / 0 | 0 / 0 |
| 7、9 | ±5 | ±109.999 | ±0.01、±0.03 | ±1 / 0 | 0 / 0 | 0 / 0 |
| 10 | ±5 | ±109.999 | ±0.04 | 0 / 0 | 0 / 0，armed=1 | 0 / 0 |
| 60 | ±5 | ±109.999 | ±0.54 | 0 / 0 | ±0.005 / 1 | 0 / 0 |
| 250 | ±5 | ±109.999 | ±2.44 | 0 / 0 | ±0.10 / 1 | 0 / 0 |
| 990 | ±5 | ±109.999 | ±5.00 | 0 / 0 | ±0.10 / 1 | 0 / 0 |

- early、late、1ms 分别在第 2～6、12～16、12～21 拍限行。新版两方向解除后持续到达目标，F 全程为零。repeat 在第 550 和 650 拍同向改到 4 再回到 5 mm/s，也不补打。
- reverse 在第 10 拍直接反向，此时 r 仍沿旧方向，候选正常建立。第 70 拍反向 F 为 0.005 A，第 260 拍达 0.10 A，全程只启动一次。normal 无触限，首次给定和回零后反向各启动一次。其余限行组在回零后反向均独立启动一次。旧版和新版使用相同的反向输入，实测第 250 拍为 0.095 A，测试在第 260 拍断言满幅。
- [模型与 MEX 专项对照](compare_start.m)对 early、reverse 各跑正负方向，每组 2000 拍、每拍 14 个环路观测量，最大绝对差为 0。初次用 `k/10000` 计算末拍时刻时，与固定步长网格差 2.78×10⁻¹⁷ s，末拍 I 差 0.00075 A。单独改用 `k*0.0001` 与求解器网格一致后消除差异，误差阈值保持 10⁻¹¹。
- 通用模型与 MEX 回放 14500 帧，最大绝对差 8.273×10⁻¹²。e4_03 默认基线 10000 × 55 一致。原 r1 用例用本次 ERT 跑出 136 行，与首轮 CSV 逐字节相同，包括退坡、退出和再给定。r1 脚本自带原版本标签。原模型 `runtime_y` 初值告警仍在，使用默认零值。

## P2-3　重连显示与保存归属

[Studio](../../../../../scripts/motor_control_studio/loop_tuning.py)对应 `8be428d`。界面按控制器回读显示。普通重连读到非零请求号及版本不会自动写入目录设置。收到本次操作的受理回执后，按请求号和版本确认采用，写入提交时的目录键。连接中断只保留用于核对的提交信息。无回执时，在相同目录键和双核启动身份下，核对新请求号、下一组版本和完整的已采用值。无重发、额外查询或运动请求。

[重连前后数据与流量](roots.json)来自同机隔离 QSettings、Qt 窗口和 localhost 双核 C 回环。基线用相同操作复现写错目录，首次启动测试曾在反馈就绪前超时，重跑后到达覆盖断言。A 的速度为 D 组，B 仅把 Kp 改为 0.035。另输入未应用位置 4.6 和未通过校验的速度草稿。下表每对数字为速度 Kp / 位置 Kp。

| 事件 | A 保存 | B 保存 | 界面采用 | 本步 34 / 35 次数 |
|---|---|---|---|---|
| B 调好，切回 A | 0.030 / 4 | 0.035 / 5.5 | 0.035 / 5.5 | 0 / 0 |
| 基线仅 TCP 重连 | 0.035 / 5.5 | 0.035 / 5.5 | 0.035 / 5.5 | 0 / 0 |
| 新版仅 TCP 重连 | 0.030 / 4 | 0.035 / 5.5 | 0.035 / 5.5 | 0 / 0 |
| 新版 A 冷启动 | 0.030 / 4 | 0.035 / 5.5 | 0.030 / 4 | 1 / 1 |
| 新版 B 冷启动 | 0.030 / 4 | 0.035 / 5.5 | 0.035 / 5.5 | 1 / 1 |

两次冷启动均保留同一 TCP 端口和设置文件，分别重载全新的双核 DLL 和 Studio 进程。首次有效反馈后速度、位置采用 tick 分别为 5015000、5865000。两组速度的 Ki / L / 补偿 / 幅值都为 0.15 / 0.60 / 开 / 0.10。丢回执后同目录确认 0.019875，仅发送一次。另验受理后切目录、受理后断线、错请求号、错值、错版本和不同目录。见[用例](../../../../../tests/test_e4_review.py)、[Qt 子进程](../../../../../tests/e4_restore_client.py)、[单拍错位](slots.json)、[分组恢复默认和六位小数](restore.json)。

## 版本与复核命令

本机根目录为 `D:/Project/AXU5EV/.runtime/e4/d6/`。从 MATLAB MCP 保存实机模型，两处脚本外的模型布局未变。通过原入口生成 Cortex-R ERT，15 个导出源文件与生成目录逐字节一致。[本次配套](manifest.json)与[回退清单](../../review119/manifest.json)各 26/26，包内文件各 45/45，生成输入各 25/25、22/22。两个启动配置、双 ELF、FSBL、BIT 和 Windows 快捷方式的实际加载路径见[验证摘录](validation.txt)。冻结参数一致，PL 摘要 968149401，沿用已有硬件报告。

| 配套 | 当前 | 回退 |
|---|---|---|
| 模型 / 包 | 1.184 / e4_04 / package23 | 1.179 / e4_03 / package |
| 双核身份 / schema | 0e18cec / 9 | 53cdaa9 / 8 |
| R5F | app23/control/build/control.elf | app22/control/build/control.elf |
| A53 | app23/network/build/network.elf | app22/network/build/network.elf |
| 启动 | app23/network/_ide/launch.json | app22/network/_ide/launch.json |
| Studio | 桌面 Motor Control Studio.lnk | ../app22-studio-d55fa75/Motor Control Studio app22.lnk |

审查版另存为 `app23.7ad70da` 和 `package23.7ad70da`，清单 26 项与 r2 一致。两版启动均含 MBDL4_E4_Unified_Auto 和 MBDL4_E4_Unified_Manual。未连接板卡、上电、下载或重跑 PL。板端启动、实机回退、实际断电恢复、ARM 耗时与运动均为 NOT_RUN。

MATLAB MCP 在实机源已加载、工程脚本和本目录及上级目录在路径上时运行以下命令。W 是本次独立输出目录 `.runtime/pr120r3/run` 的绝对路径。重生成另选空目录。

```matlab
axu5ev_experiment_generate_control(fullfile(W,'ert_work'),fullfile(W,'r5'))
addpath(fullfile(W,'ert_work'))
compare_model(W)
compare_start(W)
```

沿用 `scripts/e4_params.py` 的 import-ert、restage、verify 以及 `verification/experiment/e4/firmware.ps1` 的 app23 离线构建入口。复核使用仓库根目录、Studio venv、GCC 和已有的 E4_TEST_PENDING 只读输入。SIL 的输出目录须未占用。测试提交 `5a5147b`，另在补入保存归属断言后单独复跑 test_restore_policy。

```powershell
$e = 'verification/experiment/e4/review120'
$d6 = 'D:/Project/AXU5EV/.runtime/e4/d6'
$env:E4_PACKAGE = "$d6/package23"
$env:PYTHONPATH = 'tests;.'
$env:QT_QPA_PLATFORM = 'offscreen'
python "$e/r3/soft_limit.py" .runtime/verify_r3_soft --cc gcc
python "$e/r1/review_sil.py" .runtime/verify_r3_exit --cc gcc
python "$e/sil.py" .runtime/pr120r3/run --cc gcc --baseline-only
python -m unittest test_e4_review.Review.test_directories test_e4_handshake.Handshake.test_tuning_lost_receipt test_e4_review.Review.test_restore_policy test_e4_review.Review.test_feedback_slot test_e4_review.Review.test_restore test_e4_handshake.Handshake.test_app22_rollback
python scripts/e4_params.py verify "$d6/package23"
python scripts/check_a53_ro.py --e4 $d6 app23
```
