# Motor Control Studio · Windows 离线验收

基线 `kazecode666/AXU5EV@c82862010345fd6c0259e261ceb94d6279fa2ea2`。以下均为 Windows Qt 平台已显示窗口的客户区截图，通信端为 127.0.0.1 上的 GEM3 C 服务及模拟 PL。两次运行的临时端口、诊断序号和取样时刻各自独立。

| 对照场景 | 第一版 | 本次提交 |
| --- | --- | --- |
| SELFTEST，CURRENT，零给定，20 s 视窗 | [五图总览](selftest-before.png) | [默认电流监视](selftest-after.png) |
| REAL，IDLE，单次读取 diagnostics | [原诊断表](real-diagnostics-before.png) | [分组及快照时刻](real-diagnostics-after.png) |

第一版在 1366 宽客户区内的 dq 纵向图例被裁切，左栏的完整帧回执挤低了给定与提交按钮。新版将图例放在图题行，把帧回执放到可展开详情中。保留四页签、深色基调、模式给定、连接区与全局软件 STOP。启动断开、Trace 回看、标定快照及尺寸检查如下。

- [初始窗口](startup.png)与[Trace 回看及有效样本统计](trace-statistics.png)采用 1366 × 720 客户区，为 1366 × 768 屏幕预留系统窗口空间。
- [宽屏 SELFTEST](selftest-wide.png)采用 1920 × 1016 客户区。两组尺寸在 2560 × 1440 桌面设置窗口大小检查。
- [REAL 标定与反馈](real-calibration-125pct.png)采用 Qt 125% 缩放，逻辑客户区 1080 × 570，顶部 STOP 和当前 profile 常驻，标定区在左栏内滚动。

## 验证记录

| 项目 | 结果与范围 |
| --- | --- |
| Windows Qt 原生窗口 | 两种 profile 各自连接本机回环，SELFTEST 显式选择并进入 CURRENT，REAL 保持 IDLE。检查实时、回放、标定和诊断截图。 |
| `tests/test_motor_control_studio.py` | 6/6 PASS，含重连无自动命令、STOP 在下载批次间优先、暂停绘图继续写 CSV、REAL 禁止与校准回执、断线结束记录、R02/R03 准备文件核对。 |
| 统计与连续性 | 有效值 1、3、9 加空值及重复帧，得到 N=3、均值 4.333、总体标准差 3.399、RMS 5.508、峰峰 8、最小 1、最大 9。缩放后仅 1 个有效值。另测 tick 回绕、ID 不连续、时间倒退及 1800 个输入后的 1000 条缓存上限。 |
| 原有记录 | 用第一版留下的六帧 NDJSON 打开记录页，以 Qt 鼠标事件点选 0.006 s，读出 Ia −1 A、Ib/Ic 0.5 A。打开文件时保持断开。 |
| `tests/test_motor_control_ethernet.py` | 4/4 PASS，本机 C 服务与客户端。记录下载和时序命令均仅在主机夹具中验证。 |
| 板卡连接、JTAG、ARM、真实反馈、功率运动、Vivado/Vitis/SDF | `NOT_RUN` |

显示缓存按既有 60 s / 1000 条上限保留，长时原始数据继续使用趋势 CSV。保持约 10 Hz 默认轮询。本次交付单游标、现有 NDJSON 回看与当前视窗统计。双游标差值、趋势 CSV 回读、诊断历史差分、图像导出、记录旁车及更高轮询率留作可选后续。

## PR66 R1 修订验证

审查基线为 `a09a920f34db9b383aa31a88756e833dbc57be50`。在 Windows 原生 Qt 上，先用鼠标在 10–20 s 手动视野点选 15 s，再暂停绘图并输入倒退的 tick，旧版在“游标应已隐藏”的断言处失败。修订后旧游标和统计立即清空，继续绘图后视野回到 0–20 s，新段统计为 N=1、均值 −3。另一项定向测试覆盖 uint64 正常回绕、缺帧和单独缩放纵轴时的横轴跟随。

`tests/test_motor_control_studio.py` 8/8 PASS（Windows Qt，20.807 s），含 SELFTEST、REAL 本机 C 回环及原有 STOP、暂停记录、候选准备检查。本轮实板验证为 `NOT_RUN`。

| Windows 回环实际窗口 | R1 审查时 | 修订后 |
| --- | --- | --- |
| SELFTEST · CURRENT，默认双图 | [原实时页](selftest-after.png) | [实时页](r1-selftest.png) |
| REAL · IDLE，125% 标定快照 | [原标定区](real-calibration-125pct.png) | [反馈标定定位后](r1-calibration-125pct.png) |
| REAL · IDLE，单次诊断 | [原诊断表](real-diagnostics-after.png) | [诊断表](r1-diagnostics.png) |
