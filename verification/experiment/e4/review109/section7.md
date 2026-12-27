# PR #109 第 7 节 · CH5 复审整改

审查起点 [45fb63c](https://github.com/kazecode666/AXU5EV/commit/45fb63c1d7b78831703b41e8e7a3c20a44462147) · [现场原记录](field.md) · [当前操作与数据说明](CH5_ZH.md)。以下数据均来自离线模拟，未填入实测表。

## P2-1　配置核实后仍可能没有有效电压

原版在 b = 100.5 count、N = 100 时，活动与采样版本已为 3/3，bus_pending = 0。持续 3 秒后仍超时并丢失本轮三相确认，无法单独撤销。

[Qt 回环](../../../../tests/test_e42_flow.py)使用真实 Studio 确认、工作线程及本机双核 C 测试端。原夹具以 2048 为零，启用时电压始终有效。半计数用例仅在 Qt 收包处合成 CH5 原码、电压及相应有效位。请求、回执、时基、启动对、掩码、版本、B16 和三相回读均来自回环。未向板卡或固件注入。

两组各做一次三相校准。第 3 版在 N = 100 时直接撤销，第 5 版先恢复至 N = 101，核对再撤销。下表逐条交叉核对 experiment.json 的请求、回执、`ch5_checks`、`phase_windows` 和 trend.csv。每组 ticket 依次为 4～7。各首帧均在匹配回执后 50000 tick，R5 帧前进，活动及采样版本相同，校准点数 1024。请求号与 tick 仅标识本次运行。

| CH4 | PC / IPC 号 | 版本 | 掩码 | 受理 tick → 首次配置回读 tick | N = 100 持续时间与结果 |
|---|---|---:|---:|---|---|
| 关 | 169 / 6 | 3 | 23 | 373110000 → 373160000 | 3.424 s 后直接撤销 |
| 关 | 244 / 7 | 4 | 7 | 556310000 → 556360000 | 撤销已核实 |
| 关 | 255 / 8 | 5 | 23 | 581110000 → 581160000 | 3.462 s 后恢复，首个有效 tick 749460000 |
| 关 | 334 / 9 | 6 | 7 | 774210000 → 774260000 | 撤销已核实 |
| 开 | 169 / 6 | 3 | 31 | 382810000 → 382860000 | 3.403 s 后直接撤销 |
| 开 | 242 / 7 | 4 | 15 | 561060000 → 561110000 | 撤销已核实 |
| 开 | 253 / 8 | 5 | 31 | 585860000 → 585910000 | 3.409 s 后恢复，首个有效 tick 754210000 |
| 开 | 332 / 9 | 6 | 15 | 778960000 → 779010000 | 撤销已核实 |

启用时 B16 = 6586368，撤销后为 0。N = 100 时电压为 null，CSV 留空，FOC 和预充未开放。恢复帧按原码、B16 和 G24 = 51200 核得 0.00152587890625 V。原整数偏置有效 0 V 用例保留。恢复时故意送入 3 V、版本不符、掩码不符及旧帧均不能通过。

## P2-2　提交与回读归属

[会话用例](../../../../tests/test_ch5_session.py)用隔离 Qt 窗口、模拟工作线程和真实本地记录器控制收包顺序。原版允许在 A 提交后结束趋势。回执前结束时，B 可能误记请求、回执和结果。回执后结束时，B 可能只记结果。

- 应用与撤销各在回执前、回执后首个新采样前尝试按钮和直接调用，均不能普通结束 A。收到匹配配置后立即恢复，即使电压无效。每次只提交一次。
- 两种操作各在上述两个时刻点 STOP，工作线程立即收到 STOP。A 的核对结果为 interrupted，最后核实步骤分别为本机提交、回执已核对。另开 B 后重放 A 的延迟消息，B 无旧操作、旧回执、虚构的换算更新或撤销。A 原件字节不变。
- 另测主动断开、启动对变化、拒绝、错 ticket、错请求号、超时、CSV 与清单写入失败及 A 的失败回调晚于 B 开始。写入失败显示记录不完整，无法保存时不假定磁盘留有终态。

## P2-3　前页末点

[同页与跨页对照](../../../../tests/test_e42_recording.py)在基线的 8 个分页子场景均失败。修复后第 400/401 行同一观测只计一次。第 399、400 点均值 −3655 count，有效 2/2，重复数分别为 1 或 3。原码变化、削顶、STOP、连续重复中间的 STOP、仅采样号相同或仅 tick 相同均在打开下一页前拒绝。下一独立点只出现一次，合并各页等于整页读取。

## P3-1　状态提示

原版成功后 STOP 再切页仍显示“已应用”，等回执时被抢占仍显示“待回执”。现在成功后 STOP 显示“本轮待核”，抢占时显示“已中断 · 结果未确认”。重配和清除成功后显示“未标定”。切页和回放旧回执不恢复旧确认或按钮权限。

## 公共刷新回归

[原刷新用例](../../../../tests/test_e4_refresh.py)在 150% 缩放下复跑。两次端点绘制相隔 24.9695 s，20 s 视窗、宽 940 逻辑像素。1037 个位置检查点均为 (168, 168, 233)，103 次横轴绘制均为 5 s 间距。右端从 242.956 s 滚至 263.165 s，PC 保存从 15 增至 221。STOP 一份回执。保留[上轮逐帧证据](refresh.md)。

## 本轮定向验证

**本轮 66 项通过，无跳过。** 下列四组依次通过 45 项计算、记录与相关回归，14 项会话测试，6 项 Qt 回环和 1 项公共刷新。按用例全名去重统计。第 6 节原有的 47 项不计入本轮。

以下为开发复核命令，按组单独执行。使用现有桌面 Python、本机编译器、离线配置和隔离记录目录。现场操作不依赖命令行。

```powershell
$py = 'D:/Project/AXU5EV/.runtime/studio/venv/Scripts/python.exe'
$env:PYTHONPATH = 'tests;.'
$env:QT_QPA_PLATFORM = 'offscreen'
& $py -m unittest -v test_ch5 test_e42_recording test_e42_stop `
  test_studio_performance.PerformanceTests.test_paged_csv_reference_validity `
  test_studio_performance.PerformanceTests.test_page_boundary_break `
  test_motor_control_studio.StudioTests.test_validity_and_tick_gaps `
  test_motor_control_studio.StudioTests.test_csv_review_pages_and_png `
  test_e4_studio.E4Studio.test_default_feedback_restart_cancels_apply `
  test_e4_studio.E4Studio.test_default_denied_and_stop `
  test_e4_studio.E4Studio.test_fault_and_stop_preemption
& $py -m unittest -v test_ch5_session
& $py -m unittest -v test_e42_flow.Flow.test_fractional_zero `
  test_e42_flow.Flow.test_fractional_zero_with_ch4 test_e42_flow.Flow.test_independent_bus `
  test_e42_flow.Flow.test_bus_with_ch4 test_e42_flow.Flow.test_trend_only_restart `
  test_e42_flow.Flow.test_end_with_c
$env:QT_SCALE_FACTOR = '1.5'
& $py -m unittest -v test_e4_refresh
```

**NOT_RUN**　真实系数和实机回读、现场 STOP 与断开复核、断能、功率及运动实验、RTL、综合、布线、平台和双核重建。未修改 PL、双核、协议、正式控制、保护或三相算法。
