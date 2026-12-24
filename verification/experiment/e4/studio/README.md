# Motor Control Studio 3 · E4-1 离线操作记录

Windows，2026-12-24。4 项 [Qt 定向用例](../../../../tests/test_e4_studio.py)均通过，耗时 56.360 s。截图为实际离屏窗口，分辨率 1760 × 1040。仅使用本机回环和测试专用状态，实机 `NOT_RUN`。未连接板卡、下载或供电。

| 核对项 | 结果 | Studio 原始导出 |
|---|---|---|
| [默认包跨页 STOP](stop.png) | 主机编译的 E4 C 服务与模拟 PL，连接 `127.0.0.1`，Qt 左侧人工确认 QEP，设备页读取诊断，STOP 回执后另核新反馈。日志 R5F #372 FEEDBACK → #402 STOP，监视区仍标实物待测。 | [事件与身份](stop/experiment.json) · [5 帧](stop/trend.csv) |
| [保护未配置](disabled.png) | 单独模拟 PRECHARGE 即使已选定对齐，保护仍为 `disabled`。CLEAR、预充、ARM、使能均不可操作。测试确认点击未下发这些命令，并拒绝错误身份、指纹、PL 哈希、保护来源、Q24 或协议。 | [事件与身份](disabled/experiment.json) · [8 帧](disabled/trend.csv) |
| [READY](ready.png) · [结束实验](ending.png) | 离线模拟相继确认预充、吸合、触点、使能与对齐。READY 只有继电器保持，速度模式手动启动及暂停后选位置，位置就绪前禁止目标。一次 END 进入 STOPPING，再核实 STOP。只请求一次继电器。 | [操作与状态事件](cycle/experiment.json) · [43 帧](cycle/trend.csv) · [命令和心跳时间戳](commands.csv) |
| 首故障与抢占 | 模拟速度 −30 mm/s，原因 14，首故障采样号 117000。在软件清锁存等待确认时点击 STOP。只发 STOP，重连后首故障仍在，无自动复权。再显式确认清软件锁存，回到 STOP。 | [故障与 STOP 事件](fault/experiment.json) · [4 帧](fault/trend.csv) |

第一项覆盖真实客户端、回环 TCP 和 C 处理路径。其余三项替换客户端的套接字以隔离 UI 判据和操作序列，状态、测量值、标记和时钟均由测试脚本提供。默认包参数指纹 `1f79a86de68fe304924a74213ba2862a67b3c7ba6ebd0cf35e65452223ada0a9`。带驱动的界面测试只在进程内注入 `offline-only` 记录 `offline:e4-1`，对应指纹 `965b7d0aefd381f0be521e67d2d6126d9feb11534364881cac1367059c9f26a6`，常规桌面启动不加载该文件。模拟的速度、位移和电流不能用于评价运动性能。

## 心跳与记录判读

- `commands.csv` 的 `host_ms` 从第一条命令开始，取请求发送时主机单调时钟。省略普通轮询，保留原始序号。共 42 次心跳请求，41 个间隔为 80.220–354.921 ms，中位 81.761 ms，包含两次窗口截图期间的调度延迟。目标间隔 80 ms。最后一条 #138 在模拟 STOP 后收到 `NOT_ARMED`。测试确认 worker 立即查询状态，核实停机后保留连接，停止续权，无误报警。只收到心跳拒绝不能判定已停机。
- 本次最大间隔距离 5000 帧即 500 ms 门限仅余 145.079 ms，未含真实网络、核间通信、控制器调度、丢包或设备端测量。端到端抖动上限、两端余量及滑行要另测，见[保护与失联](../control/README.md#保护与失联)。
- 正式链控制 10 kHz，发布约 1 kHz，Studio 趋势轮询约 10 Hz。CSV 中 `e4_state` 取值 0–11 依次为 STOP、FEEDBACK、CALIBRATION、PRECHARGE、ARMED、RELAY_ON、DRIVE_ENABLED、ALIGNMENT、READY、RUN、STOPPING、FAULT。`e4_step` 为退出进度，1–5 依次为减速、卸流、PWM 禁止、驱动撤销、继电器释放。
- CSV 同时保存电流、dq 给定与反馈、限幅前后电压、CH5、位置、速度、有效标志、首故障及退出采样号。保持末和降流末的 QEP 原始计数按 32 位环绕求带符号差，1 µm/count。测试中 4294967294 → 3 对应 +5 µm，角度尚未切换时该差值留空。短时序须查[控制帧](../control/README.md)和[RTL](../rtl/README.md)，低速曲线可能跳过中间步骤。

## 桌面与复跑

只读核对现有快捷方式，目标为 `D:\Project\AXU5EV\.runtime\studio\venv\Scripts\python.exe`，参数 `-m scripts.motor_control_studio`，起始目录为 `C:\Users\lww\.codex\worktrees\t11\AXU5EV`。在该目录用同一解释器执行模块入口，重定向到隔离设置并禁止建立外部连接。实际载入本工作树下的 `scripts/motor_control_studio/window.py`，标题为“AXU5EV Motor Control Studio 3 · E4 双核控制”，窗口显示且 `worker=None`，默认指纹与上表一致。未改快捷方式、原工作区或现场记录。

从仓库根目录运行。先按 E4 构建说明准备 `.runtime/e4/ert175/formal` 的生成 C 和 `.runtime/e4/ert175/formal_test/motor.json`，沿用 Studio 依赖与主机 C 编译器。每次在 `.runtime/e4/gui/<独立编号>/` 创建记录，本次编号为 `8d127e6bc1694cf294d66d206972c8cf`。

~~~powershell
$env:PYTHONUTF8 = '1'
$env:QT_QPA_PLATFORM = 'offscreen'
$env:QT_SCALE_FACTOR = '1'
& 'D:\Project\AXU5EV\.runtime\studio\venv\Scripts\python.exe' -u tests/test_e4_studio.py
~~~

[操作说明](../../../../docs/MOTOR_CONTROL_STUDIO_ZH.md) · [E4-2 无母线操作卡](../E4_2_ZH.md)
