# PR #118 第 9 节 · 快速再使能时的速度环复位

[审查基准 16c8261](https://github.com/kazecode666/AXU5EV/commit/16c826136dc04927df65d9a914e1687968f86e2f) · [R5F 和用例 ea188a7](https://github.com/kazecode666/AXU5EV/commit/ea188a7eef1a9214c0ab398f3c9712e212ff87b1) · [Studio 配套 e0c2dc4](https://github.com/kazecode666/AXU5EV/commit/e0c2dc4c4ab5b9beb9313bf50e17d4a795752eda) · [双核清单](manifest.json)

## 修复与离线结果

10 kHz 控制帧内的复位请求可能在两次 1 kHz 速度环执行之间撤销。app21 在 [R5F 卸流交接](../../../../../firmware/r5/motor_control/ax04b/e4_control.h)记下待复位标志，[适配层](../../../../../firmware/r5/motor_control/ax04b/ax04b_adapter.c)按原速度环触发沿、复位信号及本拍计数回零确认复位。若退出或 READY 期间已完成复位，直接按原流程接管。否则速度或位置模式沿用阶段 3 的复位指令，到速度环实际采到复位后再接管。READY 首拍即可发一次 SERVO。未加固定延时、退出判据或状态机，未覆盖 `iq_ref`。HALT 保持闭环。

[逐拍对照，4,680 行](speed_pi.csv) · [第 8 节原数据](../app20/position.csv) · [servo-reentry 用例](../../../../../tests/e4_control.c)

固定模拟反馈 x = 0.100 mm、v = 0。正反向、偏移 10 / 68 / 93 拍（68 拍含重复 PTP）各跑 HALT、READY 首拍和延后 2 ms 三组，每组 260 拍。以下为 READY 首拍发 SERVO 的结果，均在第 24 拍进入 READY。电流单位 A，取发送给模拟 PL 的 q 轴给定。

| 偏移（拍） | app20 恢复后至第 260 拍的给定，正向 / 反向 | app21 首次采到复位（拍） | PWM 恢复拍 app20 → app21 | app21 恢复后至第 260 拍，正向 / 反向 |
|---|---|---|---|---|
| 10 | +0.007234693 / −0.007247388 | 30 | 28 → 32 | 0 / 0 |
| 68 | 0 / 0 | 22 | 28 → 28 | 0 / 0 |
| 93 | +0.007454693 / −0.007454693 | 27 | 28 → 29 | 0 / 0 |

[正向偏移 10 拍](speed_pi.csv#L281)的两版给定在第 20 拍均为 +0.007234693 A，第 21 拍卸流归零。第 28 拍 app20 已恢复 PWM，旧给定持续到第 260 拍。app21 此时处于阶段 3，PWM 仍关，缓存中可见旧给定。第 30 拍速度环采到复位，积分和给定同时归零，第 32 拍恢复 PWM。

- 同一新增断言在 app20 控制源上失败。首拍组残留 4/6，恢复前漏复位 4/12，恢复 PWM 后 932/2,676 拍偏离全新使能基准。与第 8 节逐行核对，组别、拍号、阶段、位置参考、位置环速度给定、速度给定和 q 轴给定均一致。
- app21 首拍组和延后 2 ms 组均为 0/6 残留，12/12 恢复前实际复位，恢复后 2,666/2,666 拍匹配。两版延后组均第 48 拍恢复且无残留。12 组均为 7→3→1→3→7，继电器、许可、位置与速度反馈、QEP、参考点和有效对齐保持。18 组第 20 至 260 拍均无 `v_ref` 回弹。
- 6 组 HALT 全程 PWM 使能、闭环有效，未请求 PI 复位，保留非零积分。两版 1,560 拍完全一致。另测 HALT 后位置纠偏，初测在位置环接管前就注入位移，参考位置断言失败。用例改为观察到原 `Position_Loop_EN` 后再施加模拟编码器位移。x 从 0.100 变为 0.140 mm，参考保持 0.100 mm，速度给定 −0.100 mm/s，q 轴给定为负。此同步仅在测试内。

## 复核方法

[主机测试](../../../../../tests/test_e4_control.py)运行 R5F 控制帧、e4_03 生成代码及模拟 PL。选用 `--cases servo-reentry servo-position servo-speed`，app21 三项通过，后两项也观察到 7→3→1→3→7。app20 使用审查基准源和同一扩展用例独立编译，未写入原应用目录。

- 全新使能后取一个完整位置周期的 100 帧，按软件拍号模 100 配对。从重启首次请求 PWM 起逐拍比较 Q24 给定。表中恢复拍和样本统计从模拟输出恢复开始。用例独立核对速度环触发和计数回零，触发且 `PI_Reset_EN` 有效时断言积分状态及 `PI_Reset_Output` 均为零。比较与断言仅用于离线验证。
- CSV 的 `ready_delay_ticks` 为 −1（HALT）、0（首拍）、20（2 ms 对照）。两版相同的触发、参考值和全新使能给定共用一列。`speed_tick` 和对应版本的 `pi_reset` 同为 1 表示该拍速度环采到复位。`integral_A` 取模型积分状态，`iq_ref_A` 取模拟 PL 接收的给定。原始日志含失败记录保留在 t11 的 `.runtime/pr118/review9/`。

## 版本和边界

Vitis 2026.1 经 [firmware.ps1](../../firmware.ps1) 构建到 `D:/Project/AXU5EV/.runtime/e4/d6/app21`。A53、R5F 的 ELF 源标识均为 `ea188a7eef1a9214c0ab398f3c9712e212ff87b1`。`scripts/check_a53_ro.py --e4 <d6> app21` 通过，Auto 与 Manual 启动配置、BIT、FSBL、ELF 路径已核对。[app20](../app20/manifest.json) 与 app21 分别匹配各自清单 26/26 项，共用的 23 项一致。app21 清单 SHA-256 为 `b7cd50adf26c5fe2e27e4b5e34835d618e2455e3126cb4391c74520fcb3f2427`。

桌面 Motor Control Studio.lnk 沿用 t11 和原虚拟环境，核对实际加载路径及 app21 标识。Qt 离线 `test_app20_readonly_stop` 与双核 C 本地回环 `test_servo` 通过。app20 保留原告警解释，仅观察和 STOP。界面操作、协议、控制参数、模型和生成源、d6、e4_03（1.179）、PL、PWM、死区与保护不变。

**NOT_RUN**　模型重生成、独立 RTL 仿真、综合、布局布线、接板、JTAG、下载、上电、ARM 实时测量和电机运动。离线数据无法证明实机相电流或物理输出状态。
