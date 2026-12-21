# AXU5EV 双核 E1 实机记录 · 2026-12-21

对应 [PR #99](https://github.com/kazecode666/AXU5EV/pull/99)。AXU5EV Motor Control Studio 2.2 显示 A53_0 通信、R5F_0 控制、只读。应用 `0x4158520D`，接口 `0x41584205`。

**图 01 至 02 的 12.489000 s 内，IRQ 和 ACK 各增加 124,890，overrun 累计值保持 290,438。** 图 06 的 overrun 行在可见区域外，重连后的实测值未知。

## 原始材料与数据表

- [截图目录](screenshots/) 包含 10 张原始 WebP，仅为排序重命名。图 01 至 06 按操作者提交顺序排列，S1 至 S4 来自此前的启动和连接过程。
- [stop.json](stop.json) 保留操作者粘贴的完整 STOP 回执。图 03 的控制器请求 #1 对应 `firmware_request_id=1`，另有 `id=2388`、`decision=0`、`receipt_tick=12151985000`、`armed=false`、`stop_pending=false`。界面当时仍显示等待停机确认。
- [overrun.csv](overrun.csv) 逐项转录诊断截图，附原图路径。空字段表示未读到该值。时间为界面本地时间（北京时间），实时帧、R5 最近处理的采样和 PL 诊断快照各用独立列。`*_delta_shown` 是界面与上次手动读取的对比，图 01 的上次读数未提供。
- [intervals.csv](intervals.csv) 由端点相减得到，时间取 R5 最近处理的采样时间。未收到连续采样日志、抓包或完整诊断导出，两个 CSV 均由本次整理生成。
- [SHA256SUMS](SHA256SUMS) 覆盖除校验清单本身之外的全部资料。可在本目录运行 `sha256sum -c SHA256SUMS`。

| 原图 | 更新时间 | Studio 实时帧 | R5 时间 / s | IRQ | ACK | overrun 实测 | 界面 overrun 增量 |
|---|---|---:|---:|---:|---:|---:|---:|
| [01](screenshots/01_diagnostics_a.webp) | 17:26:54 | 1802290 | 208.718800 | 1796750 | 1796750 | 290438 | +0 |
| [02](screenshots/02_diagnostics_b.webp) | 17:27:06 | 1924280 | 221.207800 | 1921640 | 1921640 | 290438 | +0 |
| [06](screenshots/06_reconnected.webp) | 17:28:52 | 2982291 | 326.731900 | 2976881 | 未显示 | 未显示 | 未显示 |

诊断界面显示整载波周期 100.000 µs。按 10 kHz 复算，`periods_minus_irq_derived = r5_rt_time_s × 10000 − irq_frames`，三行均得 290438。图 02 至 06 间隔 105.524100 s，IRQ 增加 1,055,241，与该区间的标称周期数一致。此计算仅供交叉核对，不能代替图 06 的 overrun 读数，也无法确定原有 290438 的产生时段或原因。

## 截图索引

| 图号 | 上传时的文件名 | 画面可核对的内容 |
|---|---|---|
| [01](screenshots/01_diagnostics_a.webp) | `image(6).webp` | 第一次可见的诊断读数，COMMIT 和参考拒绝均为 0 |
| [02](screenshots/02_diagnostics_b.webp) | `image(7).webp` | 第二次诊断，IRQ、ACK 增量均为 +124890 |
| [03](screenshots/03_stop.webp) | `image(8).webp` | 帧 2178138，IDLE，STOP 已接受，RELCON、ENCON、PWM_EN 均为 0 |
| [04](screenshots/04_tcp_timeout.webp) | `image(9).webp` | 通信中断，timed out，停机状态未确认，反馈失效 |
| [05](screenshots/05_vitis_running.webp) | `image(10).webp` | Vitis 中 Cortex-R5 #0 和 Cortex-A53 #0 均显示 Running |
| [06](screenshots/06_reconnected.webp) | `image(20261221-092859).webp` | 只读连接恢复，诊断页可见 IRQ 累计值 |
| [S1](screenshots/S1_xsdb_targets.webp) | `image(2).webp` | XSDB 中 R5 #0 暂停，A53 #0 在硬件断点 |
| [S2](screenshots/S2_pl_debug_hub.webp) | `image(3).webp` | PL 下可见 Legacy Debug Hub |
| [S3](screenshots/S3_a53_main.webp) | `image(4).webp` | R5 #0 运行，A53 #0 在 network.c 第 16 行 main 断点 |
| [S4](screenshots/S4_studio_connected.webp) | `image(5).webp` | Studio 只读连接，帧 851270 |

## 复核边界

图 04 记录通信超时，不能单凭截图归因为 STOP 请求超时。图 03 和回执记录了 IDLE 下的请求处理。继电器触点、功率级物理状态及实际停机时间均未在这些材料中得到验证。

资料分支以 PR #99 整理时的提交 `c9fa309b8ccc57de4915679b8fadec8910641e9f` 为父提交。图 S3 的 Vitis 状态栏显示 `codex/sim-layout-local*`。现场 ELF 和位流对应的构建提交尚未核实。
