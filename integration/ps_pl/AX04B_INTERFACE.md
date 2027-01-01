# AX-04B 实时帧与参考接口

实时候选在 `ax04b_realtime_0` 使用 4 KiB AXI4-Lite 映射，构建目标地址为 `0x80002000`。R5 软件使用本次 XSA/BSP 给出的地址和 PL 到 GIC 的中断编号。IRQ 为高电平有效，保持到精确序号 ACK。ADC、早期帧快照、参考采用和该 AXI 从设备共用 PS `pl_clk0`，名义 50 MHz。PWM 采用保持现有 2∶1 相关时钟桥。原 `0x80000000` 观察器快照与标定、`0x80001000` PWM 状态仍有各自用途。 [实时 AXI RTL](../../hardware/axu5ev/motor_control/rtl/axi/ax04b_realtime_axi.sv) · [布线源](../../hardware/axu5ev/motor_control/bd/adc.tcl)

## E4 · AN706 调度与采用

### d6/app25b · #123 R3 离线配套

沿用下面的 d6 接口。双核 ed4d41f 和 [package25b 指纹](../../verification/experiment/e4/review123/r3/manifest.json) 共同确认版本。校验窗以实际 P0 为起点，分别为 30051、40051，持续 180 拍。峰值 (d,q) 分别为 (0.290,0.335)、(0.350,0.335) A。seen 代表完整采集，错误 7、9 先保留本窗再同拍撤权。DONE 提交及实际采用还核对有效 5 ms 测速。接管结果取本轮 flags 或 first_flags 的 bit 20。心跳内容不变。

### d6/app24b · #123 R2 离线配套

协议 1，应用 0x4534410a，schema 10，双核 ABI 0x4534000a。PL 仍为 0x45345006，参考宽度、定点格式和提交时限不变。[生成、构建及 P0 证据](../../verification/experiment/e4/review123/r2/README.md)。

- 状态 1、2 使用普通固定角 0 的 d/q 作为定子 α/β，禁止调试角。状态 3 撤固定角，采用 QEP + 候选偏置，经过两窗独立校验后进入 4。计数边界 10000 / 30000 / 42000。DONE 的 P0 必须有效且版本匹配。外部手动启动、五态、PI 及保护接口保持。
- 完整状态中的 e4.probe 含 seen 位图、error、low/high/path（µm）、theta/bias（rad）及六行 windows。行顺序 +α、−α、+β、−β、校验一、校验二。每行依次为相对起点计数、响应（µm）、起点采样号及已采用版本。seen 未置位的输出无效。hold/drop 在本版分别对应候选角锁存和校验结束。常规心跳不传 probe。
- 码 18 的 first_detail 21～30 分别对应 QEP 跳变、运动余量、辨相速度、初始残动、响应不足、正反不符、推力校验、接管残动、跨位置不符、采用或采样异常。原有采用版本检查仍可单独报码 18，编码拦截报 9。当前有效性看控制状态与 flags 位 7。历史窗口和正常退出位不提供运行授权。

### d6/app23 历史配套

协议 1、`mbdl4-e4-unified-4`，应用 `0x45344109`，PL `0x45345006`，schema 9，ABI `0x45340009`，双核 `ae7901f`。[清单](../../verification/experiment/e4/review122/r1/manifest.json) · [验证](../../verification/experiment/e4/review122/r1/README.md)。沿用下节的 PL、控制动作和诊断。无新增寄存器。原硬件摘要 968149401。

**TCP 协议补充（#122）**　沿用单连接、请求 ID、换行 JSON 与 E4 的 12288 B 上限。`version.tcp_session` 是本次 A53 启动内接受连接的序号。联合 boot、net_boot、会话和请求 ID 定位。与前一版交叉组合保留身份、状态及 STOP 核对，原版本匹配检查阻止 PREPARE。

- `drive-heartbeat` 仍只在原所有权与 IPC 成功时续期。成功行有新控制状态、首故障标识、退出拍、模式及速度上限。常规行省去 speed_peaks、hold/drop 历史详情和未触发的首故障明细，空闲 ptp 仅含 phase=0。非零任务与首故障保留详情。`NOT_ARMED` 走原状态确认。`sample`、`status` 和 `diagnostics` 保留完整 E4，不续期。见[字段和长度](../../verification/experiment/e4/review122/README.md)。
- `diagnostics.a53_link` 是序列化时快照。received_id 为已解析请求，completed_id 为已组装回复，tx_id 标识当前或最近进入发送区的回复。三者可因本次诊断或 STOP 插队而不同。session、mss 标识连接与 TCP 有效 MSS。tx_bytes 是含 LF 的总长，tx_written 是累计 COPY 成功量，tx_remaining 为差值，sndbuf_zero 表示本行曾在有待写数据时遇到零空间。
- tx_acked 仅为本行被 tcp_sent 回调确认的负载字节，可能落后于线上 ACK。stack_unsent 是最近轮询的连接级待发标志，不能按行分摊。write_blocked_id、output_error_id 为会话内最近出错的 ID，计数为会话累计。`a53_previous_link` 保留上一有效连接的最后快照。会话为 0 或缺少字段时无对应证据。应用写完、对端 TCP 确认和 PC 读完整行分别核对。
- R1 的 retry_output 也可由 lwIP 尚有 unsent 且置 TF_NAGLEMEMERR 触发。tx_output_retries 统计应用补推，tx_output_mem_errors 只统计应用调用时实际返回的 ERR_MEM。协议栈内部续发受阻也可能留下非零补推和零应用错误。仅有 unacked 不补推。详情见[实际 BSP 对照](../../verification/experiment/e4/review122/r1/ack.txt)。

SERVO 在阶段 3 准备首次请求阶段 7 时复用 `e4_start_feedback()`。仅速度许可不满足时，取消本次请求，沿原保留继电器的退出路径回 READY，不锁故障、不撤权、不自动重试。独立故障仍优先处理。已输出的对齐接管不走这条路径。

PS 帧的 `speed_trip_enabled` 取本拍测量阶段，复用原布尔字段后的对齐空位。A53 在有效 PS 组输出此位与当拍 `v_trip`（启用为 100，未启用为 0，单位 mm/s）。版本回读的 `v_trip` 仍是构建阈值 100。`speed_valid` 独立。首故障 `first_v_limit_um_s` 与峰值 `trip_enabled` 按各自事件拍保存。历史文件不按新固件重算。PWM 逻辑状态不能证明动力隔离。

- TCP 独立调参动作 `command 34 0 0 kp ki L enable amp`、`command 35 0 0 kp_pos 0 0 0 0`。动作决定 E4Plan 联合体的内容，不带运动请求。模式和 selected_revision 为零。原 56 字节 E4Plan、168 字节 Call、184 字节 Request 不变。Snapshot 从偏移 2624 追加 E4Loops 272 字节。新 Snapshot 2896、Mailbox 3136。见[静态断言](../../firmware/a53_ro/link_ro.h)。两核需同版。
- 受理返回 firmware_request_id 和该组 accepted_revision。分组暂存，尚未采用时同组新写入被拒绝。实际使用 ERT 在有效速度 / 位置拍报告的值，sample.loops 分列 speed 和 position 的 request、version、sample、tick、active。运动 command_revision 独立不变。取得有效反馈后可在 PWM 关闭时装载，无反馈时返回 NOT_READY。STOP、故障或断线先撤销输出，再取消未采用的组。两核按提交身份配对，不能混用首轮 app23。
- `pending`、`initial` 的低两位分别对应速度和位置。前者标记尚待控制拍采用，后者标记上电未调过的初值。受理清本组初值位，使能或已有反馈后的撤销清两位。只有匹配 Studio 在首次有效反馈、空闲未使能、初值位仍在且版本和请求号为零时，才可分组恢复本机已确认值。板端无持久化。
- `source` 为 0、2、3 时分别表示速度 PI 未参与、独立速度、位置内环。`end_reason` 为 0、1、2、3 时分别表示控制拍 F 归零、STOP、故障、失联。中断沿用撤销时可核实的板端采样 tick，0 表示不可用。Studio 在实际采用后标记 `speed_auto` 或 `position_auto`，这两项仅在主机侧。
- 速度拍快照含同拍分解、复位、总限差、原提交 target / version 和 P0 确认。窗口内 dq 匹配需速度 PI 参与、已提交、无硬复位、使能有效、source 与模式及已采用模式一致，还需有效组、采样号与 tick 一致、运动版本一致、P0 目标为当前帧、FOC 参考版本与当前 P0 相等。P0 实际采用的运动版本还须非零且与速度拍及命令一致。调参反馈单独核对 tick 与采样号，正常窗口为 0～10 个基础拍，诊断样本仅允许落后环路快照 5000 tick 且采样号同时落后 500，沿用计数器回绕语义。该例外不适用于 dq 匹配。相邻基础帧可能重复提交同一速度结果。每个运动版本重新累计相对位移、q 峰值与饱和拍数。补偿计数和最近起止 tick 随 sample 传送。保持原心跳与短窗。无新的高频 PC 请求。

### d6/app22 回退配套

协议 1，`mbdl4-e4-unified-4`，应用 `0x45344108`，PL `0x45345006`，schema 8，ABI `0x45340008`。双核源提交 `53cdaa9`，Studio 核对双核身份、PL、参数指纹和保护值。app15/16/17/18/19/20/21 在本版仅观察及 STOP。见[清单](../../verification/experiment/e4/review119/manifest.json)、[布局断言](../../firmware/a53_ro/link_ro.h)、[新状态机](../../firmware/r5/motor_control/ax04b/e4_control.h)。PL 沿用 d5 的接线、极性和下表寄存器，重建时使用本版策略摘要和接口版本。

| 接口 | d6 语义 |
|---|---|
| 双核 | 字节大小 `E4Plan=56`、`Call=168`、`Request=184`、`E4Status=592`、`Snapshot=2624`、`Mailbox=2880`。Snapshot 内 diag、result、e4、r5_commit 分别在 752、1200、1984、2576。 |
| 供电与控制 | 未选模式可 PREPARE 24、CLEAR 11、ARM_MBDL4 15、RELAY 13、CONTACT 19，供电校验仍在。SELECT、CONFIRM 和给定版本用于模式应用、使能、启动、更新。PAUSE 17 回 READY，END 20 正常退级并释放继电器。STOP 4 抢占。 |
| 正式使能 | Studio 在 RELAY_ON 或 READY 获得一次授权。SERVO 31 仅携带目标模式，数值给定均为零。自动按 1→3→7 使能，按需对齐。独立对齐正常回 READY，正式闭环切角确认后保持 7 接管。电压及固定角调试用原 SELECT→CONFIRM→ENABLE→START，按版本和回读推进，不自动对齐。 |
| 临时操作 | HALT 33 受控减速，恢复零速或按当前位置保持。位置环进入时沿用零速指令，待 ERT 本拍更新位置参考再交接。PAUSE 17 退至 1，END 20 退到 0，STOP 4 直接抢占。PWM_OFF 32 的 7→3 语义保留用于协议兼容，Studio 不再提供此入口。 |
| 扩展状态 | e4.flags 位 17 为本次伺服授权，18 为正在单关 PWM，19 为正在受控停止运动，20 为本轮已连续接管。命令与 PL 回读分列，drive_status 位 3 为 PWM 输出逻辑，位 1 为 ENCON，位 0 为 RELCON，触点另由人工确认。 |
| 速度 | LIMIT 28 申请正上限 1～30 mm/s。应用后读 `v_limit`、`v_transition`、有符号采用目标和最终参考。P0 回读校验及阶段接管后，仅当 `stage_readback` 位 3 为 1 且状态非 `E4_ALIGNMENT`，有效实测速度绝对值 ≥100 mm/s 当拍判停。确认关闭即撤销幅值判停。回读失配仍按原故障处理。分阶段速度峰值保留符号、采样号和保护状态，测速使用 50 个 100 µs 间隔。 |
| 位置 | PTP 29 传入绝对点位或 A/B、次数、停留及 V/A/J、位置环上限。就绪后才接受。R5F 按实际到位和停留换段。CANCEL_PTP 30 取消后续段，当前返程到 A 后仍计一次。PS 侧复用双核快照 3 个预留字，`e4.ptp.arrival_revision` 非零时，`arrival_leg` 与 `arrival_sample` 给出最近完成的段与到位采样号。按实际采用时刻、方向、计数和轨迹回读对时，`v_plan`、位置环限速、位置环输出与最终参考见[模型](../../verification/experiment/e4/review116/MODEL.md)。 |
| 正常退出 | 速度与位置保留斜坡。归零、关 PWM、撤 ENCON、按需释放 RELCON 逐级核对命令采用及输出。无静止单相电流门槛，无连续 100 拍放行条件。保留命令失配、阶段超时、反馈失效及独立保护。 |
| A53 通信 | app22 仅在既有 `diagnostics` JSON 追加 `a53_link`、`a53_previous_link`。见[字段语义与限制](../../verification/experiment/e4/review119/README.md#断线取证)。无 PL 寄存器、IPC 布局和保护变更。 |
| 诊断 | app19 至 app22 的 `break_mask` 为本次 `exit_sample` 内告警并集。2 为实测速度，4 为速度参考，8 为应归零的 d/q 给定残留。`break_sample` 指最后新增告警位的样本。旧版 17、22 仍按原中断项解释，位 1 指当时的单相电流条件。首故障独立锁存。[保护边界](../../verification/experiment/e4/review118/README.md) |
| Trace | 单窗最多 256 拍。掩码 31 等启动或新给定实际采用，47 等进入卸流。准备下一窗需回送已保存的 capture_id。R5F 在读时再核实稳定 READY、无过渡、驱动和 PWM 关闭、捕获结束。保留停机、故障停机下载，命令与心跳优先。PL tick 每拍差 5000，按同一启动标识关联，不用 32 位采样号直接排序。 |

### d5/app16 回退配套

通信协议 1，`mbdl4-e4-unified-3`，应用 `0x45344107`，PL `0x45345005`，schema 7，邮箱 ABI `0x45340007`。对照[布局断言](../../firmware/a53_ro/link_ro.h)及[实物清单](../../verification/experiment/e4/review115/manifest.json)。`E4Status` 200 字节，`Snapshot` 2120 字节，`Mailbox` 2368 字节。`r5_commit` 偏移 2072。A53 与 R5F 必须处于同一固件提交，旧版 d4/app15 整套可在新版 Studio 只读和 STOP，不能混装。以下 d4 的专属差异仅供回退。

| 接口 | d5 语义 |
|---|---|
| 选择与更新 | 模式 1 电流、2 速度、3 位置、4 初始对齐、5 电压。SELECT 0 和 CONFIRM 2 由一次操作串行完成，按同一选择版本匹配。SETPOINT 1 更新当前模式。运动模式须有效对齐，位置须等待就绪。退回 READY 后重新选择。 |
| R5F → PL | `0xb8` bit10 固定试验角、bit9 电压旁路、bit8 正常退出。试验角另须 bit0 和 bit1，电压另须 bit2 复位 PI。固定角的字 4/5 为归一化 Q32 rad。电压复用字 0/1 作为有符号 Q24 V，其余模式沿用 Apeak。详见[接线及量纲](../../verification/experiment/e4/review115/pl/README.md)。 |
| 采用回读 | 第 k 拍 `p0_valid`、目标及版本匹配 k−1 的 accepted 包、tick 相邻，才给出 `adopted_revision`、模式和相应目标。电压用 `adopted_ud_v/uq_v`、`ud_ref_v/uq_ref_v`，电流字段留空。位置目标与轨迹参考、速度目标与斜坡参考分列。`command_revision` 可能已在计算下一拍。PWM 另看 `pwm_receipt` 和 `stage_readback` bit3。 |
| 首故障 | 仍由 PL 和 R5F 先封锁。实时基址 `0x80002000`，偏移 `0xdc` 低两位 1/2/3 表示 A/B/C，bit8…12 依次为三相、Udc、原码有效标志。`0xe0` 故障相带符号 Q24，`0xe4…0xec` 三相 Q24，`0xf0…0xf8` 原码对，`0xfc` Udc Q24。`fault-sample` 独立读首故障样本。缺同拍 P2509 时只保留硬件锁存值，tick 未知。 |
| 观察器历史 | 保留实时 BEGIN。在 `0x80000000 + 0x800 + (sample_id & 0x7fc)` 读 BEGIN 选 512 槽之一，按原 `+4/+8` 与 `+0xc+4×i` 取快照，末字 81 释放。P2509 发布，P2510 起读。核对 ID、64 位 tick 及 P0/FOC 版本。字 41 bit8 标识电压模式，49/50 是本拍 dq 输入，57…59 是 Q30 占空比，63/64 是提交与回执，73…76 和 80/81 是 Q20 反馈及限幅前后电压。 |

**短窗**　`trace-start 31` 复用单次 256 点，驱动使能后等首次阶段 7 采用，运行中等下一笔有效给定采用。IRQ 完成 COMMIT 和 ACK 后只记录触发身份及已有 PS 帧。诊断寄存器和历史取数留在前台，按采样号每次追一槽。`trace-start 15` 保留普通抽样。`trace-status` 报告 `trigger_id/tick/revision`、`count`、`missed`、`control_missing`、`ended_early`。同拍 PS、ADC、FOC 参考、dq 分别为 groups 的 1/2/4/8。PS 对不上时只保留 ADC，FOC 或 PWM 回执对不上不复用旧值。停止时锁定末槽，不用后续空闲拍补满。解除驱动后 `trace-read`，传输核对捕获号、批次起止索引和总数，未完成文件另存。见[中断和双核证据](../../verification/experiment/e4/review115/CONTROL.md)。

app15、app14、app13、app12b、app11 与 app10 复用 d4 PL `0x45345004`（旧 d3/app9、app7 和 app6 的 `0x45345003`、app4 的 `0x45345002` 和 app3 / app2 的 `0x45345001` 不能混用），硬件类型 3。P 为 50 MHz 逻辑相位，一拍 20 ns。选中帧 k 的 `sample_id` 加 500，P0 的 64 位 `tick` 加 5000，分别回绕。物理 CONVST、IRQ 序号、模型参考版本和传输版本分开计数。[观察器](../../hardware/axu5ev/motor_control/rtl/top/ax03c_an706_observer.sv#L80-L100) · [调度验证](../../coordination/reports/ax03c_an706_t4_r1.md#联合数字链回归) · [E4 RTL 证据](../../verification/experiment/e4/rtl/README.md)

| 相位 | 50 MHz 逻辑 | 判断依据 |
|---|---|---|
| P0[k] | 选中采样，锁存位置、时标，采用上帧排队且目标正好为本帧的参考 | 错目标、撤销或缺包不能沿用旧许可 |
| P300 | 冻结最小快照，IRQ，含无资格帧 | R5F 据 k 计算 k+1，精确 ACK 本事件 |
| P334 → P351 | 本帧测量与角度会合，锁存 FOC 输入 | 电流环使用本帧测量和 P0 已采用的给定 |
| P667 | FOC 结果，后续映射比较值 | 算出占空比不授予输出权限 |
| P2500 → P2504 | PWM 谷值采用合法整组，返回采用身份 | 另查 PWM_EN、禁止链和物理端子 |
| P2509 → P2510 | 诊断快照发布 → app15/16 前台允许读 BEGIN | 与 PWM 回执分开，发布同沿 BEGIN 仍读前一帧快照 |
| P4984 / P4985 | 最晚可接受 COMMIT / 已迟交 | 截止按 PL 完成判定计，余 16 拍 |
| P0[k+1] | 只采用目标 `sample_id[k]+500` 的整包 | 比较 accepted / applied 的版本及目标 |

名义 IRQ 至最晚接受 `(4984 − 300) × 20 ns = 93.68 µs`。AXI 写完、PL 接受、参考采用、PWM 最终许可是四件事。d4/app15 保留正式功率快速封锁与分级门控。初始禁止，配置有效不会发出吸合、使能或 PWM 请求。采样号、目标、版本、阶段采用、PWM_EN 及物理触点应分别记录。见已受理的 END 和 STOP 返回 R5F 回执 tick。退出采样号按 32 位回绕比较，状态 0 可能与上一槽采样共存。[当前证据](../../verification/experiment/e4/review114d/README.md)。

<a id="app12b-首次对齐短窗"></a>

<a id="app13-首次对齐短窗"></a>

<a id="app14-首次对齐短窗"></a>

### app15 首次对齐短窗

> 以下为 ABI 6 的旧版限制，d5 改用上方的按采用事件触发与历史缓存。

协议 1、ABI 6 及各结构大小不变。双核必须匹配 [app15 清单](../../verification/experiment/e4/review114d/manifest.json)。`trace-start 15` 仍为普通全组。沿用 `trace-start 31`， 只在 DRIVE_ENABLED、对齐模式、阶段已采用且尚未对齐时受理。位 4 仅选择此次捕获，行内 groups 仍是 1/2/4/8（PS、ADC、FOC 参考、dq）。单次，首次采用阶段 7 触发，等待不提交命令。满 256、撤权退出或 trace-stop 后冻结。沿用 trace-status、解除 ARM 后 trace-read、NDJSON 和 CSV。app11 及更早应用不接收掩码 31。

app15 在 PS 帧中保留本次测量判定阶段 `control_state`。A53 随有效 PS 组输出 `speed_trip_enabled`，实际 E4_ALIGNMENT 为 0，其余阶段为 1。阶段 7 的首次 PWM 待采用和正常运行仍判超速。首故障 `first_state=7` 且 `first_v_limit_um_s=0` 表示未启用超速判停，速度有效性另看 `first_speed_valid`。

- 复用原 PS 帧和样本的对齐空隙。IRQ 保留当拍读回 `stage_readback`（低 3 位为阶段，bit3 为逻辑 PWM_EN）、`control_state`。回执从 PL 冻结快照补齐。首次阶段 7 可先读到 55，后续为 63。模型 `alignment_state` 与 commit 是 k 生成的状态及下一拍提交，参考采用按 `p0_target == sample_id`、`p0_valid`、`p0_version == foc_reference_version` 对齐。
- [FOC 调试字](../../hardware/axu5ev/motor_control/rtl/control/motor_foc_control.sv#L181)在诊断字 41 起。57–59 为 U/V/W 无符号 Q30 占空比。63、64 与本拍 ID 一致且通过捕获、禁止及迟到检查才标 `pwm_receipt`，无回执时清 dq 组。73–76、80–81 为 Q20 的 dq 电流、限幅后电压、限幅前电压。CSV 的 `dq_limit_observed` 表示 Q20 前后可见差异，不代表桥臂饱和或实测端电压。
- `pl_sequence` 每槽 +1，采样号 +500，tick +5000。四帧 PS 历史按 ID 和 tick 同时匹配。缺失计入 `missed` / `discontinuous`，无效组不补值。过早停止或故障时可能无完整末槽，首因看 PC 记录的 E4 首故障和采样号。普通 PC 趋势保留 `first_v_limit_um_s`、切角与卸流信息。

### E4 读表与窗口

下列覆盖旧表的同名项。[实时读表](../../hardware/axu5ev/motor_control/rtl/axi/ax04b_realtime_axi.sv#L448-L478) · [同帧打包](../../hardware/axu5ev/motor_control/rtl/top/ax03c_an706_observer.sv#L619-L636) · [R5F 消费](../../firmware/r5/motor_control/ax04b/e4_control.h)。地址均为实时基址 `0x80002000` 加字节偏移。冻结字段只在 pending 时解释，0 不表示测量有效。

| 偏移 | E4 字段 |
|---|---|
| 00 / 04 / 08 | PL 身份 0x45345004 / AN706=3 / 每计数 1000 nm |
| 0c–40，54 | 共用下方状态、银行、计数、提交与相位字段 |
| 44 | bit0 QEP 就绪，1–3 均为 frame_good，7 原码收齐且合格，9 方向反转，其他保留 |
| 48 / 4c | CH1 采样版本（校准后为零偏版本）/ 本槽 CH5 独立采样版本，无新测量为 0。逐路活动与采样版本查观察器，不再把 4c 当 CH1 副本 |
| 50 | bit31 峰值有效，30:4 三相绝对峰值 Q24，3 故障反馈有效，2 综合故障，1 ERRU 低，0 ERRI 低。低四位 13 为启动 ERRI 低、ERRU 高，8 为有效双高。无效不能按双高处理 |
| 58 / 5c | 实时驱动状态 2:0 请求采用级 REL/EN/PWM，3 逻辑 PWM_EN，4 ready，5 校准完成，6 resetting，7 单次复位接受翻转。5c 为机械零点 |
| 60 / 64 / 68 | PL 参数标识 803490539 / Iq 上限 20132659 / Id 上限 8388608，后两项 Q24 |
| 6c / 70 / 74 / 78 | 快速封锁电流阈值 Q24（25165824）/ PL 首因 / 采样号 / 峰值。与 R5F 首因分别查 |
| 7c / c0 | 同帧母线 Q24 / 有符号三相和 Q24。无效返回 0，先看 c4 |
| c4 | 2:0 三相有效，3 母线换算有效，4 校准忙或已许可，5 校准完成，6 CTRL_EN，7 F_Reset_n，8 校准失败，9 配置拒绝，14:10 活动掩码，15 电流封锁，31:16 校准点数 |
| c8 | bit0 同帧负半码残差，bit1 同帧全配事务翻转位，bit2 实时全配翻转位。无 pending 时 1:0 为 0 |
| cc | 工程名义 CH5 增益 Q24，51200。R5F 初始化与生成头逐字核对 |
| d0 | 独立标定。写 1 进入，3 人工请求 RELCON，0 释放退出。读 bit0 模式、1 已接收的请求、2 本次人工许可、3 RELCON 逻辑（同 58 bit0） |
| d4 | 与 7c、c0、c4 同槽冻结的实际 G24，扩展帧 [129:98]。未启用或无 pending 返回 0 |
| d8 | 独立模式内整字写 1 设置本次人工许可，写其他值清许可与请求。模式外写入不预存许可。通过 d0 bit2 读回 |

d4 不依赖外接自动预充信号。R5F 仅在本次命令 26 校验通过后写 d8，再写 d0。退出清模式、许可和请求。独立模式保持 inhibit，CLEAR、ARM、参考提交均不得授予驱动权限。PL 使用三相有效和单相峰值、QEP、故障线、校准状态及 IRQ 应答，独立于 CH5 换算和 FOC 资格。请求只有在许可已高时才接收，许可掉线清请求。STOP、控制缓冲关闭、驱动故障或丢失应答撤销。实物触点需现场另行确认。

写 80–bc 沿用下表握手。E4 的 90 bit0 请求共享缓冲，b8 bit8 仅用于有序逐级退回。独立驱动复位走观察器 `0x80000000 + 0x134` 写 `0x46525354`，核对 58 bit7 变化及后续 50 有效双高。ADC 影子配置、校准也走观察器。PWM 诊断在 `0x80001000`。禁止把旧参考字的复位位当作本次人工脉冲入口。

观察器偏移 `100–110` 五路 B16，`114–124` 五路 G24，`128` 掩码，`12c` 非零版本，`130` 写 1 全配 7/15、2 同步校准、4 取消、8 清配置、16 只提交 CH5。最后一种只写 CH5 偏置、增益、掩码和新版本。低四位须不变，撤销时 B16/G24 归零，仍核对撤销版本。全配清 CH5 资格。独立 `an706-bus version mask B16 G24` 启用时接受正 int32 增益。切换槽使换算失效。R5F 等待同槽新版本、掩码和 d4 匹配，核对诊断快照的活动、采样版本及偏置。T10 按 `(N × 65536 − B16) × G24` 右移 16 位就近取偶得到 Q24 电压。负半码只标残差，不赋予电压有效位。FOC 取同槽有效电压。1024 点、三相校准来源与三相和另判。

观察器诊断 word 2 的 bit12 忙，13 配置拒绝，14 失败，15 超时，16 启动拒绝，17 完成，18 负半码。c4 bit8 合并 14–16。全配前读 c8 bit2，等待 bit1 翻转后才判该事务的结果。忙与 4 帧期限独立。仅在禁止且闲置时显式清配置或新全配清旧结果。c8 bit0 永不置 c4 bit3。详见[事务边界](../../verification/experiment/e4/review13/control.md)。

app11 的 `E4Status` 192 字节，`Snapshot` 1976，`Mailbox` 2176，双核 ABI `0x45340006`。快照偏移 1928 为 R5F 自身 40 位 Git 提交和终止符。A53 每次比对，版本回复含 e4_schema=6、e4_abi、a53_commit、r5_commit、firmware_commit 和 u_q24。旧 ABI 03/04/05 只读公共头，推进的旧发布报告不兼容。命令 21 仅收稳定码 13 和同一编号。码 8 直接累计连续双高，100 帧后人工核灯用 23，正式准备预充用 24 绑定 CH5 版本。

app15 的 Studio 以双核源码完整 SHA 核对配套，正式操作和客户端 PREPARE 共用 `power_ready`。保留 18 的编号并返回 BAD_REQUEST。ABI 6 原双表字段及 `stable` 留空，原 `flags` bit4 不再使用。选择 0、确认 2 后，CLEAR 11 和 ARM_MBDL4 15 继续核对 CH5、FOC 反馈与原保护条件，不置人工确认。阶段 0 三路仍关。

PREPARE 24 受理后跨 ARM 累计，100000 拍（10 秒）置 `flags` bit16，计数饱和。Studio 只显示一条提醒。正式 RELAY 受理或本轮结束清除，下轮重计。人工等待不触发原因 17，心跳、PL 采用、卸流和退出超时保留。正式控制不使用 5000 拍及 1 V 波动窗口。仅 Studio 等待 ENABLE 时用 44～50 V 作为提示，包括 READY 后再次使能。

[PL 同帧资格](../../generated/experiment/ax03c_t10_01/pl/AXU5EV_Experiment_AN706_HDL/AX03C_AN706_FOC_Qualification.sv)要求三相和 CH5 有效且 12 V ≤ Udc ≤ 60 V。[观察器](../../hardware/axu5ev/motor_control/rtl/top/ax03c_an706_observer.sv)将资格送入反馈质量位。[R5F](../../firmware/r5/motor_control/ax04b/ax04b_adapter.c)用 `ax04b_current_qualified` 核对质量和故障码。资格不足禁止进入功率，ARM 后失效按首因撤权。CH5 无效保留 STOP_BUS，FOC 失格保留 STOP_MEASUREMENT，PL 实时封锁可更早生效。ERRI、ERRU 另行联锁。12～60 V 仅为采样资格，板级过欠压动作阈值和实物效果未验证。

操作者判断预充完成后单击一次，发 RELAY 13，沿用已确认的模式版本。受理才置 `flags` bit5 并请求阶段 1。采用回读与触点实物分开，核实触点后 CONTACT 19 置 bit6，ENABLE 14 和 ALIGN_START 6 仍分步请求。独立标定继续使用 CH5_RELAY 26，许可不跨模式继承。

app11 在 `Ax05aPsFrame` 原对齐空隙（偏移 76）保存 IRQ 当帧的 `E4_BUS_VALID`，首个 double 仍在 80。沿用四帧历史按 `sample_id` 和 `tick` 同时匹配。仅当 `sample` 回复含匹配的 PS 组时，A53 发送布尔 `e4.sample_bus_valid`，Studio 用它与 ADC `valid_mask` bit4 比对。`e4.flags` bit3 是实时状态，可能已在下一帧。`bus_sample` 只标识配置生效帧。缺少配对位或跨帧变化本身不使已核配置失效，也不授予新的运行许可。配置版本、掩码、增益、偏置和逐帧换算仍各自校验。

`E4_CH5_MODE` 全程不发普通参考 COMMIT，IRQ、精确 ACK 和故障撤销保留。退出后按原条件恢复提交，真实拒绝仍按码 10 处理。

| 新增或复用的命令 | R5F 行为 |
|---|---|
| 25 CH5_ENTER | 本轮校准、掩码、版本、反馈和禁止输出合格后置 flags bit15，state 仍为 1，不需 CH5 或 ARM |
| 26 CH5_RELAY | 操作者本人现场核实预充并点击一次，revision 携带当前非零三相 cal_version。R5F 核对模式、校准、空闲与版本，写 d8=1 核对 d0=5，写 d0=3 核对 d0=15 和 58。成功后 target=1，独立模式 flags bit5 仅表人工许可，非实测预充或触点。重入重新点击 |
| 19 CONTACT | 独立模式只在请求与 RELCON 逻辑开、其余功率输出关时接受人工触点确认，置 bit6。正式流程保留原判断 |
| 27 CH5_EXIT | 释放并核对禁止输出，清请求、bit15、bit5、bit6，保留三相校准。吸合请求期间沿用连接归属及 drive-heartbeat，STOP、失联或故障撤销 |

每次 CALIBRATION 的 1024 点结果仅在验收帧比较一次 `abs(i_sum) > sum_ma`（100 mA）。通过后所有状态及前台入口均只上报代数和。独立的 `zero_ma` 检查单相峰值。CH5 回读保留 `bus_version/bus_pending/bus_sample`，新增 `bus_gain_q24`，趋势 CSV 对应 `e4_bus_gain_q24`。

新增首因字段 `first_state/first_flags/first_detail/first_sample_flags/first_expected_enable/first_cal_version/first_bus_version/first_sum_valid/first_sum_q24`。三相和为有符号 Q24 A，有效位 0 时显示未知。配置异常为 24，采样异常为 25，20 用于零偏验收或采集失败。子码 1/2 为配置超时/拒绝，3/4 为校准超时/拒绝，5 点数，6/7 三相及 CH5 版本，8 掩码，9 采样标志，10 峰值无效，11 零偏验收三相和超限，12 CH5 实际增益不符。旧码 20 无子码时原因未确定。

### 诊断能证明什么

同一 boot / net_boot 对内，对连接稳定、反馈和校准、STOP 后各取[诊断](../../firmware/r5/motor_control/ethernet/motor_control_ethernet.c#L180-L208)。记录 rt_tick、rt_sample_id、累计 irq_frames / exact_ack_count / commits / overruns / rejects，区分启动基线和区间增量。无 FOC 资格可无 COMMIT。IRQ 与 ACK 需结合在途 pending 看，新增 overrun 或 reject 须停查。换启动代号、时标异常或丢段要重新取基线。

[中断程序](../../firmware/r5/motor_control/ax04b/ax04b_main.c)的专用 AX04B_TIMING 插桩不在本包。后续需关联 PL IRQ 与 CPU 入口、快照完成、生成算法、换算写入、接受回读、ACK 退出，分别测响应、快照、算法、写入、接受和 IRQ 总耗时，计入屏蔽与抢占。再关联双核发布、核间请求/应答及 PC 时标。app3 可查帧号、回执与 PC 排队、往返、UI 派发统计，不能拆出核间单向延迟。上述板上分段、端到端及最坏值均 NOT_RUN，STA 和名义预算不作实测。见[记录方法](../../verification/experiment/e4/E4_2_ZH.md)。

## 旧 AX-04B · 0x41584201 时序

以下时间表和原始位义仅用于早期 AX-04B。E4 使用上表。

| 50 MHz 相位 | 合同和停止判据 |
|---|---|
| P0[k] | 锁存当前样本的编码器元数据和时标，按目标 `sample_id[k]` 采用上一轮已接受参考。目标不匹配、缺包、撤销时丢弃并禁止旧参考。 |
| P4 / P74 / P75 | 现有 ADC 接收器收集身份与元数据，七转换拍后给出选中原码对。新生成电流边界在其后一个逻辑拍寄存电流资格、标定版本和结果事件。 |
| P76 | AXI 从设备冻结同帧最小反馈并置 IRQ。资格为假也进入该路径。角度和 PWM 状态独立完成。 |
| P110 | 独立生成的角度与已冻结电流完成会合，供 PL 自己推进此帧的 FOC。 |
| P127 / P128 | 冻结同帧的九个 FOC 输入，下一拍开始生成核的完整 5000 拍使能周期。 |
| P443 | 定点 FOC 输出，再经生成比较值映射器递交三相整组。 |
| P2500 / P2504 | PWM 谷值采用当前选中样本身份的合法三相结果，随后将该身份回传 50 MHz 逻辑。完整 80 字诊断快照在谷值后发布。 |
| 最晚 P4984 | RTL 允许在这里完成 `COMMIT` 判定并冻结下一 P0 包，留 16 个逻辑时钟边界余量。同一 P0 边沿到达的提交拒绝。 |
| P0[k+1] | 只采用目标身份 `sample_id[k]+500` 的整包，记录实际采用版本和目标。 |

名义从 P76 到 P4984 有 4908 个逻辑拍，约 98.16 µs。板内需测量 `IRQ 响应 + 快照读 + 生成函数 + 格式转换/写入 + PL 接受`，计入非实时快照的有界屏蔽窗口，并按实际 IRQ/COMMIT/P0 事件比对。最终判据为 `IRQ 到可见接受` 小于反馈到下一 P0 的可用时间减 16 拍余量。PMU 软件段耗时和 PL 相位分别保留，绝对中断延迟以两端关联迹线确认。PR24 旧回放最大 86.017 µs 是历史线索。ARM 中断响应/执行和新的实测窗口本轮 `NOT_RUN`，通过编译或仿真也不作 WCET 证明。 [旧回放时间](../../coordination/reports/ax02c2_runtime_pl_replay.md) · [早期帧源](../../hardware/axu5ev/motor_control/rtl/top/ax03b3_adc_observer.sv)

## 原版读接口和共用 IRQ 规则

偏移按字节，32 位小端，低字在前。快照银行的本轮读事务可任意顺序重复，中间无需 BEGIN。一次 IRQ 先检查 `STATUS.pending`，读序号和完整字段，处理及提交后用同一序号 ACK。没有 pending 的快照字返回 0，不能据此推断存在第 0 帧。

| 偏移 | 字段 |
|---|---|
| `0x00` / `0x04` / `0x08` | 接口身份 `0x41584201` / 构建 `1=SELFTEST`, `2=REAL` / `1000 nm/count` |
| `0x0c` | `[0]` pending，`[1]` 锁存禁止，`[2]` armed，`[3]` 已排队参考，`[4]` 已采用参考仍有效，`[5]` overrun 粘滞，`[6]` 曾见选中帧，`[7]` 正处同步快速故障或撤销，`[8]` 曾接受参考，`[9]` 曾采用参考 |
| `0x10` / `0x14` | 当前读取银行事件序号 / overrun 总计数 |
| `0x18` / `0x1c` | 最近实际接受参考版本 / 目标样本号 |
| `0x20` / `0x24` | 最近实际采用参考版本 / 目标样本号 |
| `0x28` / `0x2c` | 本次提交结果 / 最近 P0 样本号 |
| `0x30` / `0x34` / `0x38` | 选中样本号 / `tick[31:0]` / `tick[63:32]` |
| `0x3c` / `0x40` | 同帧 ABZ 原始计数 / 非法跳变累计 |
| `0x44` | `[0]` 编码器就绪，`[1]` 电流有效，`[2:3]` A/B 已标定，`[4]` 饱和，`[5]` TEST 标记，`[6:7]` A/B 捕获有效，`[8]` 双通道齐备，`[9]` 编码器方向 |
| `0x48` / `0x4c` / `0x50` | 标定版本 / ADC 配置版本 / 同帧故障字 `[0]` ERRI、`[1]` ERRU，1 为有效故障 |
| `0x54` | 当前 P0 相位，0…5000 饱和，独立于冻结银行 |

旧 ACK 与错误序号都是无动作。精确 ACK 和新事件同拍时，旧银行释放，新银行立即锁存，pending 保持。未及时 ACK 就有新事件时，旧银行不变，新事件计入 overrun 且触发禁止。事件序号按选中事件前进，包括被记录为丢失的事件。整包完全相同的重复帧不重发 IRQ。同身份的计数、资格或故障有变化时仍允许进入安全调度。无反馈时不等待无限重试。 [端口与传输验证](../../verification/experiment/ax04b/ax04b_realtime_axi_tb.sv)

## 写接口、格式和执行状态

| 偏移 | 字段 |
|---|---|
| `0x80` | ACK 精确事件序号 |
| `0x84` | `1=STOP`、`2=CLEAR`、`4=ARM`。写入独立命令值。 |
| `0x88` / `0x8c` | 目标 `sample_id+500` / `COMMIT` 密钥 `0x434f4d4d` |
| `0x90` | R/W bit 0 请求 `CTRL_EN` 输入缓冲使能，复位与 STOP 清零。SELFTEST 的外部缓冲门控保持低。 |
| `0xa0` / `0xa4` | Id/Iq，带符号 A/Q24。原版分别为 ±8388608 和 ±5033165。E4 分别为 ±8388608 和 ±20132659。 |
| `0xa8` / `0xac` | 电角速度 rad/s/Q24 的低/高字，带符号 40 位扩展到 64 位 |
| `0xb0` / `0xb4` | 电角偏置 rad/Q32 的低/高字。软件归一化后，RTL 接受 `[0,26986075409)`。 |
| `0xb8` | `[0]` 固定角选择，`[1]` PWM 请求，`[2]` PI_Reset，`[3]` 参考合法，`[4:5]` RELCON/ENCON，`[6]` F_Reset，`[7]` OE_Disable |
| `0xbc` | 传输版本。相对上一已接受版本须为模 `2^32` 正向半区差值。 |

参考模板由目标字与 8 个参考字组成，每次 `COMMIT` 尝试消耗这一轮的写入掩码。全字写齐、有效密钥和字段、当前免过期、锁存反馈源的本帧身份、下一个精确目标、单槽空闲和新传输版本都成立才接受，shadow 也可在之后重写而不影响队列。`0x28` 返回 `0=未尝试`、`1=已接受`、`2=迟交或错误目标`、`3=忙`、`4=包不完整或格式非法`、`5=旧/重复版本`、`6=安全拒绝`。AXI 的 `BRESP` 说明总线写入状态，`accepted_version/target` 和 `applied_version/target` 分别说明 PL 排队和 P0 采用。

格式校验覆盖电角速度的有符号扩展、偏置区间、电流限制、保留位和许可一致性。PWM/REL/EN 请求要求本帧完整资格与引脚条件成立，且和 F_Reset 互斥。无 PWM/REL/EN 请求的安全包仍可更新诊断和运行态。旧版 F_Reset 可通过采用的安全包单独请求，外部控制缓冲的可用性仍由硬件定义。STOP、配置撤销、overrun、非法参考提交和 armed 后缺包的 P0 均撤销在途状态。快速故障立即通过独立禁止链，去除故障后还需显式 `CLEAR` 和 `ARM`，增加版本本身不解除禁止。P0 停止或 R5 停提交后，最后一次接受起 10000 个逻辑拍的看门狗使参考失效。应用 FPGA 引脚层还按候选配置硬禁止门极及驱动使能。 [PWM 集成](../../hardware/axu5ev/motor_control/bd/pwm_clock.tcl)

## 定向复现

```powershell
.\scripts\motor_control_run_rtl.ps1 -Suite ax04b-axi
.\scripts\motor_control_run_rtl.ps1 -Suite ax04b-chain -Ax04bMode SELFTEST
.\scripts\motor_control_run_rtl.ps1 -Suite ax04b-chain -Ax04bMode REAL
```

AXI 测试使用缩短周期覆盖总线背压、有效与无效 IRQ、重复状态变化、半写、忙、过期、序号及采样回绕、同拍 ACK、overrun、故障撤销、F_Reset 分离及看门狗，共 866 项断言通过。实际源联接仿真使用 5000 拍帧长，每种配置均观察到 3 次无效和 3 次有效调度、1 次固定角采用、1 次正常角偏置采用、2 次实际 PWM 谷值采用。标定应用版本 7 后单独写入影子版本 99，合格帧仍上报版本 7。上表 P76/P110/P127/P443/P2500/P2504 由两种配置的联接测试实际观察。R5 侧由测试平台作 AXI 主机。 [测试入口](../../scripts/motor_control_run_rtl.ps1) · [联接测试平台](../../verification/experiment/ax04b/ax04b_chain_tb.sv)
