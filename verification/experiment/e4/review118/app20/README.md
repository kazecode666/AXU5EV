# E4-5A · app20 复审验证

[kazecode666/AXU5EV #118 第 8 节](https://github.com/kazecode666/AXU5EV/pull/118#review118-fixes) · [第 7 节实测及 app19 离线交付](../README.md) · [操作卡](../CARD.md) · [app20 清单](manifest.json)

审查基准 `4178a89fdf5950b0f24421c5bced0c47ab49fcbe`，分支 `codex/e4-remove-idle-current-gate`。本轮均为离线结果。

## 8.1 位置环交接

[修复 0aa9b1a](https://github.com/kazecode666/AXU5EV/commit/0aa9b1a9f260bcc5fd472bfcfe270356020a4e67)。R5F 适配层复用 e4_03 的速度、位置计数和触发沿。位置环重新进入前，速度环沿用既有的零速指令，Host 跟随实测位置。计算新位置参考的当拍选回位置环。未改动 ERT 内部状态、速度斜坡或 PI 输出，未增加定时器和退出条件。

[定向用例](../../../../../tests/e4_control.c)在修复前后运行相同的 18 组注入。固定 0.100 mm、0 mm/s，目标 0.160 或 0.040 mm。先推进 6000 拍，对齐位置节拍，再偏移 10、68、93 个 100 µs 控制拍。偏移 68 拍用往复 PTP，其余用单次给定。每次操作后记录 260 拍。

[4,680 行逐拍数据](position.csv)中 `direction` 为目标方向，`ready_delay_ticks` 的 −1 为 HALT，0 或 20 为 PAUSE 后在 READY 首拍或 2 ms 后手动 SERVO。两版逐行比对后，阶段、x_ref 和 v_ref_pos 完全一致，故合列。v_ref 和 iq_ref 分列，iq_ref 取提交给模拟 PL 的有符号 Q24 给定。各组按文件顺序连续运行，保留原有积分状态。

| 偏移 10 拍，HALT 后拍号 | x_ref (mm) | v_ref_pos (mm/s) | app19 v_ref (mm/s) | app20 v_ref (mm/s) | 正向 app19 / app20 iq_ref (A) |
|---|---:|---:|---:|---:|---:|
| 20 | 0.100 | ±0.20 | 0 | 0 | 0.003619313 / 0.003619313 |
| 21 | 0.100 | ±0.20 | ±0.01 | 0 | 0.003619313 / 0.003619313 |
| 40 | 0.100 | ±0.20 | ±0.20 | 0 | 0.009624302 / 0.003619313 |
| 90 | 0.100 | 0 | ±0.19 | 0 | 0.009374321 / 0.003619313 |
| 109 | 0.100 | 0 | 0 | 0 | 0.006383836 / 0.003619313 |

- 旧版 **10/18** 组回弹。偏移 10 拍时三种操作分别从第 21、27、47 拍回弹。偏移 68 拍时 HALT 与首拍 SERVO 回弹。偏移 93 拍两版均无回弹。
- 新版 **0/18** 组回弹。第 20～260 拍 v_ref 保持零，旧目标及往复任务均未恢复。HALT 全程保持 PWM，12 组下使能再使能均观察到 7→3→1→3→7，许可、CTRL_EN、RELCON、行程基准和对齐保持。再将模拟反馈移至 0.140 mm，保持目标 0.100 mm，v_ref 正常调节至 −0.100 mm/s。
- 生产 IRQ 与 ERT 的主机测试通过。运行 `tests/test_e4_control.py` 的 `--cases servo-reentry servo-position servo-speed ptp-stop ptp-fault ptp-loss warnings`，沿用 d6/package。退出告警位仍为 2、4、8、8、14、14。

## 8.2 调试中断与 8.3 退出告警

[修复 e7d97d8](https://github.com/kazecode666/AXU5EV/commit/e7d97d8999bd3d59b53420e392ff42aff8358bda)。[Qt 用例](../../../../../tests/test_e4_studio.py)使用实际 Studio 控件与模拟通信，8 项通过。

- 调试 ENABLE 绑定本次确认编号。取消后不再发 START。仅当同一编号的有效状态为 6、目标 3、驱动低七位 51，且已有 PAUSE 权限时下使能一次。临时过期撤销启动，待有效回读，采样中断、通信失败和故障仍按原失效逻辑处理。
- 电压开环、固定角电流均覆盖 ENABLE 发出后切页、取消、过期再恢复、START 被拒。四种中断均只发一次 PAUSE，前三种没有 START，拒绝后不重试。READY 能换模式，再由人工使能才输出。另核对 STOP 抢占、迟到应答、编号不符、无许可、采用中、回读不符、已运行、结束和故障状态，均不误发。
- 在 READY 保留 1.2 mm/s 等组合告警。点击、拒绝或 PWM 回读不符时保留，确认重新输出后两页恢复当前提示，位置参数错误可见。历史波形保留一次标记，采样号 123500。同次 HALT 回 RUN 保留告警，首故障优先。app19 与 app18 在新入口只读且允许 STOP，app19 沿用退出告警解释。
- [双核 C 回环](../../../../../tests/test_e42_flow.py)的 `test_servo` 通过，覆盖电流、速度、位置、HALT、下使能、手动再使能和 END。

## 8.4 CH5 自动带出

[修复 7c60987](https://github.com/kazecode666/AXU5EV/commit/7c609875d70652b096879c734fabfa75475ee394)。复用已有的回读记录、配套校验和三点重算。候选读取独立，保留手工编辑保护。仅在未找到合格历史时查待下发 P3。

`test_ch5_sources` 用临时实验目录，原 P3 只读复制，合格历史为模拟数据。未开记录和正在记录各跑以下 5 组，全部通过。

| 候选 | 来源与回读 |
|---|---|
| 新合格历史与旧待下发并存、待下发损坏、最新历史损坏且前一条有效 | 三种情况均取有效历史，G24 51200、B16 6569984 |
| 只有有效待下发 | 原兼容 P3，G24 57638、B16 16013616 |
| 历史量程与待下发测量链均不匹配 | 无草稿，不可应用，未下发 |

8 组有候选的操作均在取消时零下发，重新确认后各下发一次，回读版本 3、掩码 23，原三相零偏和版本不变。未开记录保持未开，记录中保留核验事件。模拟系数仅供离线验证。

## 8.5 构建与复核

Vitis 2026.1 通过 `verification/experiment/e4/firmware.ps1` 构建到 `D:/Project/AXU5EV/.runtime/e4/d6/app20`。双核 ELF 均读得 `0aa9b1a9f260bcc5fd472bfcfe270356020a4e67`。`scripts/check_a53_ro.py --e4 <d6> app20` 通过，Auto、Manual、BIT、FSBL 与 ELF 路径一致。清单 SHA-256 为 `1f1a53fa4fa0e084bbca1de86c0f8e4f28d2bbe70096e0be4cc87a47010b71d4`。

保留 app19。两个版本各 26 项逐一匹配各自清单。app19 的适配源按审查基准核对，app20 按本轮提交核对。桌面 Motor Control Studio.lnk 从 t11 以原虚拟环境运行 `-m scripts.motor_control_studio`，核对实际导入路径与 app20 版本。008、009 原件哈希未变。原始日志在本机 t11 的 `.runtime/pr118/review8/`，含修复前失败记录与复测。

沿用 d6、XSA、BIT、FSBL、e4_03（1.179）、生成源及原控制协议。PI、PWM、死区、位置到位条件及 PTP 换段规则不变。**NOT_RUN**　模型重生成、独立 RTL 仿真、综合、布局布线、板卡连接、JTAG、下载、上电、ARM 实时测量和电机运动。实际停稳、保持与输出仍待人工审查后另行实测。
