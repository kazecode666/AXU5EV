# PR #122 · 9802 通信复盘与离线验收

[kazecode666/AXU5EV #122](https://github.com/kazecode666/AXU5EV/pull/122) · 2026-12-31 · `codex/e4-heartbeat-reply-timeout` → `main` · 基线 `abadf0dc0d2c327e875f7c45eecb2c8f984ed6cb`。实际软件基线为 #121 R1，双核 `f8252c0`、Studio `a35f4e4`。原始实验、BSP、编译目录与 ELF 留在本机。

**结论**　现场能确认 A53 已处理到 9802 并组装回复，PC 只读到 1460 B。旧版即使发送空间足够也主动把尾部留到下轮，且零空间不留痕。这两个问题可复现并已修复。仍无法断定现场尾部停在哪一层。两版离线稳定负载都能通过，现场根因和新版 ARM 长稳均待实测。

- `b1b2bcd6e1aaa95c36f0aad4a66d55df1dba5019`　共用发送与会话取证。[发送对照](transport.txt)
- `72feabbfedeeb6673bf7cc138ebde0d4a9fd70a3`　心跳分层，双核构建标识。[混合数据](mixed.json) · [构建](build.txt) · [清单](manifest.json)
- `681db37c77fef6194cb7c874cbd1c6d03bc09313`　客户端、Studio、历史显示及测试。[窗口与回归](studio.txt)

## 1　019 现场时间线

[重算脚本](field.py)读取 `20261231_171933_速度闭环实验_019` 的 experiment.json、trend.csv 和 PR 附录两块 JSON。[原件摘要与重算值](field.txt)包含文件 SHA256。断线时清空的 identity 由记录的 device、e42、末次状态和重连诊断交叉核实。R5F boot 131328，A53 net_boot 16711681，Studio 无本地编辑。`link_context`、`last_disconnect` 与本机原件相等。后 20 条完全重叠，去重为 9763–9802 连续 40 笔。22 心跳中 21 笔成功且均为 2726 B，RTT 中位 1.782、最长 8.138 ms。17 笔 sample 为 6021–6031 B，1 笔诊断 3937 B。

| ID | 动作 | 排队 ms | sendall 返回至首次读取 ms | 至收齐或失败 ms | 累计 B |
|---|---|---:|---:|---:|---:|
| 9800 | 心跳，R5 帧 4712543，IPC 4894，RUN，余 4999 拍 | 14.635 | 1.584 | 1.592 | 2726 |
| 9801 | sample，tick 24624530000 | 4.238 | 1.602 | 1.614 | 6022 |
| 9802 | 心跳，received 为空，TimeoutError | 1.390 | 1.208 | 351.029 | 1460 |

- 北京时间 17:24:28.291 的速度 SERVO #7473 至 17:26:17.770 末事件 109.479 s，至 17:26:17.791 断线归档 109.500 s。独立对齐更早。全程 404.02 s、3622 新帧，989 个 RUN 样本的给定、参考、速度均为零，位置 2.794–2.795 mm。控制器阶段峰值 −0.2 mm/s 在另一个采样拍。没有固定两分钟故障的证据。
- 9800→9802 发送返回相隔 81.920 ms。9802 定时器滞后 11.1 ms、事件交付 UI 0.1 ms，首次读取后又过 349.821 ms 才报错。心跳行的 tick 来自上次 sample。末笔没出现长排队、零字节、超容量或 JSON/ID 解析错误。不能排除 recv 期间线程调度延迟。按上一行估算尚差 1266 B，旧日志缺少 9802 实际总长、逐次读取边界和 TCP 序列。
- 诊断 9780 早 1056.806 ms。重连诊断 159 当时的 received/completed/tx 是 159/158/158，正在组装 159。其 **上一连接** 为 9802/9802/9802，IPC、写阻、输出错误、ERR_MEM 和补推均无记录。可排除请求从未到达解析器、没有生成回复、已记录的 IPC 失败或 #119 输出补推触发。旧 tx_id 只说明进入应用 FIFO，未证明心跳受理、成功 COPY、DMA 出线或对端 ACK。旧 [#3677](../review119/README.md) 连首字节和字节数都缺，不能并为同一故障。
- 9801 采样号按 50 MHz tick / 10 + 500 得 2462453500。末次 PWM 采用号 2464223000，差 3539 个 100 µs 周期即 353.9 ms。PC 从 9801 发送返回至失败 353.382 ms。两时钟无绝对同步，差约 0.52 ms 只支持先后顺序。1139365500 是此前对齐退出的 pwm_off_sample。367 次诊断至重连 overruns 恒为 211574，增量 0。
- 重连 state/target 均 0，drive_status 160，rt_ctrl_enable、pwm_use_permission 均 0，stop_reason 1、first_reason 0。符合连接关闭触发 STOP 并撤权，未见码 11。CTRL_EN 关闭时 rt_fault 4 单独不能证明过流。重连读数不能反推断线瞬间物理输出或断能延迟。
- 019 目录只有以上两文件，实验记录中未找到本轮抓包。核查同轮网卡与 Windows System、NetworkProfile/Operational（17:18:25–17:26:30），没有 17:26:17 对应链路重置事件，最后一条网络配置事件在 17:19:09。没有同期 GEM 描述符、物理错误、A53 最长轮询间隙或 PC 内核接收队列记录。

## 2　按字节追踪

**PC 与 IPC**　[客户端](../../../../scripts/motor_control_client.py)用一个连接、单请求在途。发送前确定总截止点，每次 recv 用剩余时限，E4 握手后上限 12288 B，按 LF 收齐并验 ID。只查本次新块中的 LF。timeout、EOF、半行或协议异常沿现有关闭路径，不续时、不重发。`first_byte / last_byte` 是用户态非空读取时间，`rx_reads` 统计非空次数，`received` 只在收到完整行后赋值。[worker](../../../../scripts/motor_control_studio/worker.py)独立于 GUI，保留排队、开始、发送、接收、完成和 UI 交付时间。普通请求可能占住一个时隙。STOP 在当前请求结束后抢占普通作业，主动断开先尝试 STOP。失联保持输出未知。维持约 80 ms 心跳、100 ms 采样调度与原诊断周期。

[分派](../../../../firmware/r5/motor_control/ethernet/motor_control_ethernet.c) → [e2_ordered / e2_exchange](../../../../firmware/a53_ro/reader.inc)按会话校验递增 PC ID 和所有权，核对双启动号、构建、IPC serial、PC ID 与 STOP ack，普通 10 ms，STOP 50 ms。R5F 对有效 E2_HEARTBEAT 在授权或既有继电器维持条件下调用一次 t11_status_received。串号只消费一次。拒绝 NOT_ARMED 后原连接查 status，核对权限、输出、退出阶段。FIN 或 tcp_err → mbdl4_disconnected → request_stop，独立失联保护仍为 5000 拍。主机双核试验两次各续到 5000，读 sample、diagnostics、trace-status、status 各推进 10 拍后余 4960。断开后无原所有权、无重放。另测失联 5000 拍保护。

**发送**　[eth_service.c](../../../../firmware/r5/ethernet/eth_service.c)按行取请求，优先处理已到达的 STOP。先前回复仍按序出队。若 STOP 已执行而前一行未交完，completed_id 可领先 tx_id。[NetService](../../../../firmware/r5/ethernet/eth_platform.c)只对 E4 A53 改为每轮至多一次 `tcp_write(COPY, min(sndbuf, remaining))`。成功才消费该长度并输出。空间不足、为 0 或写 ERR_MEM 都保留未交部分，由下一轮前台在条件恢复后推进。已 COPY 由栈接管。仅沿用 #119 输出 ERR_MEM 且 unsent 非空、毫秒变化时的补推，栈自行排空就撤销。无新增等待、扩容、无条件重发或轮询。

| 同输入 | 旧实现 | 当前实现 |
|---|---|---|
| 空间 8192 B，2726 B 回复 | 首轮 1460，余 1266，需再轮询 | 首轮 2726，一写一输出 |
| 6031 B，窗口受限，输出返回 OK | 分五轮调用 5 次输出 | 一轮 1 次，后 100 轮无额外输出 |
| 首轮只给 1460，随后 100 轮空间 0 | 余 1266，blocked ID 仍 0 | 同样等待，有 sndbuf_zero 记录 |
| 恢复 333 B，再注入写 ERR_MEM | 余 933，恢复后正确 | 同样正确，记录对应 ID |
| 尾部输出 ERR_MEM、栈自排、STOP、换连接 | 原机制能通过 | 保留通过，另核对累计 ACK、上一会话和残余清空 |

[回调注入](../../../../tests/e4_link.c)逐字节校验同一执行顺序。transport.txt 中 held window 是全程累计输出数，旧 5→6→10，新 4→5→5。这里的写入次数与 TCP 包数无一一对应关系。诊断字段语义见[接口合同](../../../../integration/ps_pl/AX04B_INTERFACE.md)。上次发送完成后仍保留数字。当前行是 TCP 流末尾，成功写入累计到连接未确认数。tcp_sent 先扣最老字节，本行回调确认量 = max(0, 本行已写 − 全连接未确认)。测试跨两行确认 1726+300 只记 300，又跨两条长回复和 STOP 只记 STOP 的 17。接受新连接重置，空复位不抹上次有效快照。

**BSP 与未决分支**　核对本机 `d6/platform/dual/psu_cortexa53_0/net/bsp` 的 include 及 `libsrc/lwip220/src/lwip-2.2.0`。NO_SYS=1、计时器启用，TCP_MSS=1460、TCP_SND_BUF/TCP_WND=8192、MEM_SIZE=131072、TCP_SEG 池 256，TX/RX 描述符各 16。配置 MSS 与实际协商值须区分。GEM3 IRQ 95 在 [gem_irq.inc](../../../../firmware/a53_ro/gem_irq.inc) 屏蔽并置待处理，前台 motor_control_gem_poll 调处理器再开中断。[network.c](../../../../firmware/a53_ro/network.c)连续轮询，NetService 先 xemacif_input、sys_check_timeouts，后应用收发，再服务记录。无固定实测间隔，IPC、序列化和其他前台工作都会占用时间。

- tcp_out.c 的 tcp_write 仍受队列与内存限制。tcp_output 取对端窗口与 cwnd 的较小值。tcp_in.c 恢复 snd_buf、调用 TCP_EVENT_SENT 并可继续输出。xemacpsif.c 在空闲描述符 ≤5 时尝试回收，无空间可返回 ERR_MEM。xemacpsif_dma.c 的 emacps_sgsend 按 pbuf 链申请 BD，发送完成处理回收。xemacpsif_hw.c 的 emacps_error_handler 对 DMA HRESP、TX 下溢/缓冲耗尽等有独立处理。应用输出返回值无法覆盖异步错误。
- [实际 d6 栈离线注入](stack.c)以合成 netif 驱动 tcp_input 和 sys_check_timeouts。窗口 1460 时一次 COPY 2726、输出 OK，仍有 1266 unsent、1460 unacked。ACK 并开窗后自动发尾。另一组已提交两段，仅确认首段，350 ms 后仍有 1266 unacked，初始 RTO 6 个慢时钟拍，在此定时相位 2750 ms 才首次重传。这只证明两条路径都可能超过时限。现场没有对应 ACK、窗口或 RTT 序列，不能据此选定根因。未改 BSP、GEM 参数或 PC 网卡。

## 3　短心跳的字段去向与长度

保留相同动词。版本和参数指纹在 version 核对，原有 A53/R5F 版本匹配与状态许可不变。每个成功心跳提供独立的新控制快照，不拼接旧 status，也不附加一次完整查询。

| 消费者 | 每次成功心跳使用的字段 | 详情来源 |
|---|---|---|
| 客户端、worker | id、boot、net_boot、r5_frame、匹配时的 ipc_request_id、armed、heartbeat、stop_pending | version 的固件标识和 tcp_session，拒绝后原有 status 核对 |
| 状态栏、许可、模式和调参 | selected_mode、selected/confirmed/dispatched_revision、selection_confirmed、clear_confirmed、position_flags、drive_status，E4 的 state、step、wait、target、flags、drive_status、healthy、stable、settled、cal_version、bus_version、bus_gain_q24、bus_pending、bus_sample、v_limit、v_transition | 选择与提交回执分开，采用值、loops 采用拍、实际位置电流速度取 sample，保持原反馈和标定核对 |
| 故障、退出、位置 | first_state/reason/sample、reset_fault/epoch、align_frames、angle_switched、alignment_exit_ok、exit_mode、break_mask/sample、exit_sample、pwm/en/relay_off_sample，PTP phase | 非空闲任务保留计划、端点、到达拍及保持详情。存在首故障时保留完整 E4。fault-sample、完整 status、命令、诊断和记录继续保留详情 |
| 设备页、趋势、历史 | 心跳仅刷新当次控制状态 | 移出无故障心跳的其余 first_*、speed_peaks、hold/drop 计数/位置/速度与空闲任务详情由完整回读和采样提供。设备页缺峰值时仅用独立有效的 sample，采样不前进就不续鲜。状态接收和采样推进各有原 350 ms 有效期。历史按原拍读取，缺失留未知 |

9800 紧凑重排，speed_peaks 和 ptp 连分隔符各 1122、229 B。下表为[生产序列化实测](mixed.py)，含 ID 和 LF，起始 ID 9501，跨至五位数。数值、任务与有效阶段影响长度，故与现场大小有别。常规成功行均小于本地配置 MSS 1460，现场实际协商值未知，接收仍按流处理。

| 场景 | 原 B | 新 B |
|---|---:|---:|
| 对齐 / READY | 2089 / 2546 | 817 / 839 |
| 零速 / 速度给定 5 | 2616 / 2621 | 838 / 843 |
| 退出阶段 10 | 2612 | 834 |
| 位置 PTP 阶段 1 | 2792 | 1078 |
| 零速完整 status | 2596 | 2596 |
| 故障后 NOT_ARMED / 随后完整 status | 33 / 2801 | 33 / 2801 |

## 4　离线结果与限制

[分片用例](../../../../tests/test_e4_fragments.py)使用生产 ObservedClient 与可控时钟。两版同输入，2726 B 分为 1460+1266，在 2 ms、341 ms 正确收齐，尾部缺失、零字节超时、持续慢到均在 350 ms 终止，半行 EOF 报错。840、6022、12288 B 任意分片且 LF 独立到达时成功，12289 B 拒绝。断言一次发送、ID 和完整内容、异常关闭。旧版原有循环接收已能处理正常分段。没有为 1460 B 特判。

**混合回环**　同机、同测试、先原后新。生产客户端经 127.0.0.1 TCP 连接主机编译的 A53 解析/序列化、实际应用 FIFO 与 R5F/ERT。固定零速 RUN，按模拟 20 ms 步进，每 80/100/1000 ms 调心跳/sample/diagnostics，含轮询额外 IRQ。每版模拟 600 s，实际用时 34.030 / 33.176 s。每版 14100/14100 成功，0 超时，R5 帧与 sample tick 严格前进，最大 IRQ 心跳间隔 83 ms、采样间隔 103 ms。加速运行的主机最大发起间隔 19.877 / 12.000 ms。下表为客户端调用墙钟耗时，含解码。此层不包含板端网卡、GEM 或真实调度抖动。

| 请求 | 各版完成 | 原 / 新 B | 原 P50 / P95 / 最大 ms | 新 P50 / P95 / 最大 ms |
|---|---:|---|---|---|
| 心跳 | 7500 | 2616–2621 / 838–843 | 0.822 / 1.155 / 3.920 | 0.678 / 0.990 / 5.486 |
| sample | 6000 | 5518–5549 / 5518–5549 | 1.054 / 1.433 / 14.696 | 1.059 / 1.440 / 8.113 |
| diagnostics | 600 | 3616–3646 / 3844–3874 | 0.870 / 1.169 / 1.518 | 0.899 / 1.288 / 2.235 |

**实际 Qt 窗口**　[原始摘要](studio.txt)的 LOAD、WIRE 来自 [e4_load](../../../../tests/e4_load.py)，四元组为条数、中位、P95、最大。原版取同机 #121 R1 归档，窗口轮次独立。新版 PySide6 offscreen 实际录制、调参页、连续拖选和绘图，电流 4.086 s、84 请求、36 新样本，速度 4.035 s、82 请求、35 新样本，均零错误。速度窗口心跳原 2709 B、新 843–844 B，最大间隔 98.543 / 105.020 ms。新 RTT 1.241 / 10.401 / 18.104 ms，排队 9.644 / 17.636 / 21.751 ms。GUI 10 ms 定时器实际间隔最大 209.994 / 245.049 ms，不能当成线上 RTT。另一次切换和退出测试的模拟连接心跳间隔最大 345.032 ms。窗口调度与耗时有波动，未据此宣称整体时延均下降。

- 双核 Qt 流程包含电流 0.125 A、对齐后零速、速度 10→0、位置、HALT、PAUSE、再启动和 END，调参输入、同拍回读、记录导出。另测曲线交互、PTP、断电配置恢复和丢回执后回读不重放。
- 实际 Qt 通信线程在 6022 B 诊断第二次读取时插入普通作业和 STOP，读完整行后下一笔为唯一 STOP。原生 FIFO 在 Trace 首块滞留时优先执行 STOP 并取消下一块，核验原 256 条记录连续。主动断开 STOP 拒绝、超时、半行、EOF、迟到和未授权心跳保留原行为。重连只查状态和诊断，不恢复运行。核验首故障、自动归档、导出、旧 019 回看、当前/上次会话分离及短心跳不能让过期采样重新有效。
- 早期合跑两次退出告警测试分别在模式可用和待确认断言失败，单独复跑通过。同步模拟连续注入状态而未同步推进样本时间，易受运行时长影响。仅调整测试夹具，为每对注入帧同步时间戳。保留两次失败摘要。随后 12 项合跑、独立长回复 STOP 和最终 4 项复核通过，另 5 项定向和实际窗口流程通过。生产时限及断言均保留。

## 5　配套与回退

[Vitis 2026.1 结果](build.txt) · [双核及依赖 SHA256](manifest.json)。按仓库 firmware.ps1 在 `D:/Project/AXU5EV/.runtime/e4/d6` 复用现有 PL 和平台。e4_04（1.185）、package23、schema 9、ABI 0x45340009，参数指纹 `b1341ecd022728707d3b52e715b5356ec6d7b4dd8d30680211df000d62bfc6ba`。A53 与 R5F 的载入段均为 `72feabb`，核验导入编译单元 4 / 8 和 Auto、Manual 的 BIT/FSBL/ELF 配置。未修改 R5F 控制、模型、生成代码、PL 或既有整定。

| 位置（相对 d6） | 用途 |
|---|---|
| `app23/network/build/network.elf`、`app23/control/build/control.elf` | 新双核，启动项在 `app23/network/_ide/launch.json`。原桌面入口的实际工作目录为 t11 |
| `app23.f8252c0` | [#121 R1 清单](../review121/r1/manifest.json)匹配的完整旧工作区。回退时整套恢复为原名 app23，同时改用 d6 同级 `app23-studio-a35f4e4/Motor Control Studio app23 f8252c0.lnk` |
| `app23.f8252c0.ide` | 原工作区原样保留。原 Auto 中 psuInitTclFile 已由空值变为工作区路径，runPsuInit 仍为 false，路径分隔符也有变化。匹配副本用既有 `app23.2e0d901` 中与 #121 清单哈希相同的 launch.json 恢复 |
| `app22`、`package`、e4_03 | 原配套和 d6 同级 `app22-studio-d55fa75/Motor Control Studio app22.lnk` 保留。[#119 清单](../review119/manifest.json) |

三套清单各 26/26 逐文件复核，当前 app23 比旧 app23 仅两 ELF 哈希变化。回退前关闭 IDE 并将当时的 app23 单独保留，整套切换后按清单复核，不混用。按实际快捷方式工作目录和解释器导入，旧/新 × 旧/新四组主机握手与 STOP 通过。两组错配 power_ready 为假，PREPARE 在发送前拒绝。app22 另核对入口与源标识。历史识别保留 f8252c0 的告警与速度保护口径，未将其加入新运行许可。原有调参恢复继续按固件版本区分。

## 6　最短现场复测卡

**本轮 ARM 实机、现场抓包、下载、上电和运动均为 NOT_RUN。** 仅供用户另行安排。

1. 先在无驱动输出、未获运行许可状态用单一连接核对 version、status、diagnostics。记两端 boot、tcp_session、MSS、端口与 ID。按实收长度分组，选接近 2726 B 和 6 KB 的完整行。已有有效反馈时可读 sample，否则允许 NO_SAMPLE。可查 trace-status，仅有匹配的已冻结记录且状态允许时读 trace-read。未授权心跳只会得到短拒绝，不能替代运行态等长对照。无需造许可或发送运动指令。
2. 若再中断，先留通信明细和自动记录，按输出未知处理。手动重连一次，立即保存高级诊断 previous，按双 boot、会话和 tx_id 对齐。另行安排时用 Wireshark 只看实验 TCP 流（实际端口，默认 5002）。记录 ID、方向、序号区间、累计 ACK、窗口及重传时刻，按 LF 确认总长。结合采集位置和网卡卸载判断。
3. tx_remaining 大于 0 先查前台推进、sndbuf_zero 和同 ID 写阻。已交完但未确认时对照 unsent、窗口、ACK、重传和 GEM。若 PC 侧已连续收齐至 LF 并确认而应用只读部分，查本机调度与 recv 时序。ACK 到达 TCP 不代表 UI 已读，单端缺证时保留未知。运行态长期复测另由用户决定。

## 离线复核入口

- 在仓库根使用 Studio Python、`PYTHONPATH=tests;.`、`QT_QPA_PLATFORM=offscreen`、E4_PACKAGE 指向本机 d6/package23。将 PR 附录两段 JSON 分别另存本地后运行 `python field.py <019目录> <通信.json> <重连.json>`。本节脚本均使用所在目录的完整路径。
- `python -m unittest -v test_e4_fragments test_e4_link`。旧版用同一测试和回调模板配旧源，去掉测试定义 `-DPROGRESS`。窗口方法与模块名见 studio.txt，使用现有隔离设置和本地测试输入。
- `python mixed.py <新输出目录> 600 [主机DLL]`。省略 DLL 时按当前检出构建夹具。对照时各配同版 scripts 与本机编译的 motor_control_3.dll。分别在新进程运行 `python owner.py <DLL> owner` 和 `python owner.py <DLL> trace`。`pairing.py <旧夹具目录> <新夹具目录>` 由两入口工作目录各运行一次，仅用替身套接字。
- [stack.c](stack.c) 使用本机 lwip220，宿主临时 include 复制 BSP 的 lwipopts.h、xlwipconfig.h，arch/cc.h 仅引入 stdio.h。MinGW GCC C11，依次包含临时 include 与 lwIP src/include，链接 src/core/*.c、src/core/ipv4/*.c、src/netif/ethernet.c，运行生成的主机程序。无物理网卡。未把厂商文件放入 Git。
