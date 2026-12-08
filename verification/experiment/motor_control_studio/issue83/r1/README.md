# PR #84 R1 离线复验

## P1 实时反馈过期

整窗事件回归使用确定性时钟。先送入新帧，再重复同一 tick，分别由下一包和窗口定时器跨越 0.75 s 处理过期。修复前，第一种路径留下“实时反馈”标签，第二种路径仍保留标定面板中的旧样本。修复后，两个入口共用同一失效处理。底栏、当前反馈、校准观测和状态同步变为不可用，趋势只插入一个间断，STOP 仍可用。之后继续发送同 tick 的帧和同 ID 的不同 tick，均不恢复状态，也不增加统计有效点。有效的新采样身份到达后，界面恢复，曲线保留间断。PC CSV 仍按收到的包记录，包括重复包。

[125% 过期窗口，合成帧](repeated-expired-125.png)

## P2 波动、回卷和 Vdc

- 单通道菜单通过自动缩放保留直流电平与真实毫伏级波动，五路总览可一键恢复。用已归档 Trace 复验 CH1 电压，256 个有效点，波动量级约 2.90 mV 峰峰，RMS 标注含直流。[125% 单通道回看](single-channel-125.png)
- AN706 诊断端点加入对正常 32 位采样 ID 回卷的比较。测试覆盖 4294967000 到 704、64 位 tick 向前 10000 拍及成对计数增量，并拒绝 tick 复位、计数回退、ID 不匹配和过长窗口。
- 约 3656.4 count 的 CH5 读数及其约 11.16 V 的名义外推不得录作正式零偏或实测母线值。按独立参考确认实际零点和正斜率，达不到条件则保持 CH5 停用。独立 QEP 排查仍按电气、隔离和现场授权要求进行。[Vdc 标定说明](../../../an706_board_feedback/20261208/nominal_gains.md#后续获准后的无功率核对)

## 回归

[Windows 100% 全套日志](windows-100.txt) · [Windows 125% AN706 专项日志](windows-125.txt)

使用既有 R01 归档和本机 127.0.0.1 回环 fixture。原始记录、冻结候选、RTL、R5F 固件、协议和 Issue #82 桌面入口保持原样，无实板或功率操作。

从 PR 的 worktree 根目录运行。每次换用新的输出目录。

```powershell
$python = 'D:/Project/AXU5EV/.runtime/studio/venv/Scripts/python.exe'
$env:QT_QPA_PLATFORM = 'windows'
$env:QT_FONT_DPI = '96'
$env:QT_SCALE_FACTOR = '1'
$env:STUDIO_EXPECTED_DPR = '1'
& $python tests/test_motor_control_studio.py --candidate-root D:/Project/AXU5EV --output .runtime/pr84-r1/review100/run --screenshots .runtime/pr84-r1/review100/screens -v
$env:QT_SCALE_FACTOR = '1.25'
$env:STUDIO_EXPECTED_DPR = '1.25'
& $python tests/test_motor_control_studio.py --candidate-root D:/Project/AXU5EV --output .runtime/pr84-r1/review125/run --screenshots .runtime/pr84-r1/review125/screens StudioTests.test_an706_window_expires_repeats_and_recovers StudioTests.test_an706_raw_observation_offline StudioTests.test_an706_diagnostic_comparison_across_sample_id_wrap StudioTests.test_an706_feedback_diagnostics_and_trend -v
```
