# E3 · MBDL4 无母线整口控制

[kazecode666/AXU5EV · Draft #106](https://github.com/kazecode666/AXU5EV/pull/106) · [任务书](../../../coordination/tasks/e3_mbdl4_interface.md) · [中文操作卡和回退](CONTROL_ZH.md) · [分类表](record.csv) · [离线结果](RESULTS.md)

整口工程沿用 `7739dc8`。按 PR #106 更新接入 [Studio 3](../../../docs/MOTOR_CONTROL_STUDIO_ZH.md)，见[共用界面与同帧复核](STUDIO_P2.md)及[首版验证](STUDIO.md)。FC2.54 26 针直通排线整口接入，RELCON、ENCON、F_Reset 逐项操作。六路 PWM 和 PWM_EN 在逻辑末端硬禁止。操作者已在此前版本确认连接和软件初态。新版只做了离线验证，实物、操作与驱动响应待现场核实。

Studio 在禁止态下遇到轮询与操作短间隔同帧，只允许限时补读一次。重复帧记为 `SAME_FRAME`，不贡献反馈或命令票据。开缓冲后不等待同帧，STOP 和断开优先。详见[逐请求时序](publish_trace.csv)。

## 分工和隔离

| 映像 | build_id / ABI / App / PL | 能力 |
|---|---|---|
| **本轮整口** | `mbdl4-e3-control-1` / 0x45330013 / 0x45334103 / 0x45335003 | 共享缓冲，三项中只选一项，启动项 `MBDL4_E3_CONTROL_Manual` |
| 保留单项 RELCON | `mbdl4-e3-relcon-1` / 0x45330011 / 0x45334101 / 0x45335001 | 仅继电器，ENCON 硬禁止 |
| 保留单项 ENCON | `mbdl4-e3-encon-1` / 0x45330012 / 0x45334102 / 0x45335002 | 仅使能，RELCON 硬禁止 |
| 正式 E2 | `mbdl4-e2-1` / 0x45320001 / 0x4158520d / 0x41584205 | [原工程及其保护](../../../coordination/reports/e2_dual_control.md)，不用于此项 |

- [整口构建](build.ps1)指定 E3_PROFILE=3，使用正式参数、T10 预处理与原 FOC。观察器保持隔离配置，禁止正式驱动和复位路径输出。实时 AXI 的三条专用线分别连接 J16.9/10/11。六路 PWM 固定低，PWM_EN 固定低。正式 ARM、CLEAR 不能授予 E3 动作。E3_PROFILE 默认 0，原驱动顺序、PI、控制模型、生成源及 MC_TRIP_READY=0 保留。
- 沿用 #103 的 A53_0 GEM3 与 R5F_0 控制分工、单连接、核间序列和非缓存共享区。R5 核对 PL、参数与量程后才写入。A53 核对 R5 身份及参数。现场由桌面 Studio 完成 E3-1。点“连接”核对禁止态，在“实时控制”单次确认，在“设备状态”核对身份与反馈，在“实验记录”保存实测和导出，退出前 STOP 并核对恢复。完整步骤和回退见[操作卡](CONTROL_ZH.md)。[整口脚本](../../../scripts/e3_control.py)仅供开发与离线排障，禁止同时连接另一客户端。E3 不开放正式控制、心跳或标定命令。
- [反馈判读](../../../scripts/e3_feedback.py)核对源帧、启动代号、IRQ 进度、缓冲请求及 PL 资格。故障字低四位依次为 ERRI 低、ERRU 低、聚合禁止、分路同步有效。当前帧 measurement_fault 与同 ID、tick 的 PS fault 对照。独立 IRQ 快照容许同帧或恰好下一帧，故障状态须一致。关闭缓冲时反馈无效。控制器无法直接读到转换器 /OE、排线通断或驱动板实际响应。

## 整口协议

1. 握手 version，等待双核和采样推进。允许 status、sample、diagnostics 与 E2 记录操作。开缓冲用 `e3-open`。动作和开缓冲均须紧接本连接上一条 sample，依次回传 boot、net_boot、stop_epoch、sample_id、tick 低字和高字。reset 还必须在六个值后追加 `CAUSE_CLEARED`，只在操作者核实故障原因消除后使用。票据只用一次。STOP、轮询、重新握手、Trace 均不能延长动作或重放票据。
2. R5 以最新 IRQ 核对空闲、禁止锁存、缓冲、输入和新鲜度。时间差小于 500 个控制周期，ID 与 tick 同步推进。反馈资格针对数字通道，不伪造母线、零流或位置资格。读回 PC id、IPC 号、action_mask、decision、input_fault、before 和 receipt_tick。decision 为 0 表示逻辑受理，1–5 为会话、过期、非空闲、缓冲、无效，6–9 为 ERRI、ERRU、双路及聚合禁止，10–12 为未取得连续资格、机会已用、PL 未确认。主机先行阻止时保留样本和 ABORT 原因。
3. [PL](../../../hardware/axu5ev/motor_control/rtl/axi/ax04b_realtime_axi.sv)要求连续两份一致有效的 P300 帧，每帧匹配 P0，ID 步长 500，无超期或 IRQ 覆盖。RELCON 与 ENCON 只接受双高，快速故障异步封锁。F_Reset 单独允许稳定双高或与聚合故障相符的锁存低。清锁存的票据、双核快照和最新 IRQ 必须指向相同故障字。确认来自操作者，控制器不能自行判断物理故障原因是否已消除。禁止制造故障。
4. 每次打开缓冲只有一次硬件尝试。失锁、故障变化或丢失资格使已建立的会话失效。动作恢复须 STOP、关闭共享缓冲、重新取得新帧和人工发出新请求。无排队联动，无自动重发。旧单项配置仍沿用每次 PL 复位一次及 0x94 专用地址。

| 命令 | 实时 AXI 偏移与 action_mask | 标称本地窗口 |
|---|---|---|
| e3-relcon | 0x94，1 | 4,990,000 拍，约 99.801 ms |
| e3-encon | 0x98，2 | 4,990,000 拍，约 99.801 ms |
| e3-f-reset | 0x9C，4 | 按原驱动复位宽度 5,000 拍，约 100.001 µs，低后回高 |
| e3-revoke 及 STOP | 共用优先停机通道 | 提交到 PL 的写入拍撤销，正常关缓冲留出 8 拍空闲间隔 |

0x58 低字节 e3_status 中 bit0/1 为继电器和使能逻辑，bit2 为正在拉低 F_Reset，bit3/4 为零，bit5 为共享缓冲请求，bit6 为反馈一致资格，bit7 为本次机会已用。**bit6 包含稳定的低锁存状态，单独不能许可吸合或使能。** 高位 e3_reason 为末次硬件撤销原因，0 无、1 STOP 或关闭缓冲、2 故障变化或失锁、3 IRQ 覆盖、4 缺帧或无效、5 其他联锁、6 本地到期、7 PL 拒绝。复位后核对新启动记录。正式 armed 全程为假。

已在 A53 接收队列收齐的 STOP 和 e3-revoke 优先取消未处理行，不能抢占网络在途或已执行事务。断开或换连接触发停机。STOP 回执预算 50 ms，普通 IPC 10 ms。回执后核对禁止状态、stop_pending 清除、逻辑请求清零和后续新帧。重启由初始化停机、对端代号变化、缺 ACK 或本地限时撤销。复位和失锁会立即禁止，正常关缓冲的空闲间隔不能用于推断此类瞬态。

时钟标称 49,999,500 Hz。吸合或使能窗口略低于 1,000 个控制周期，给提前撤销和仪器记录留量，不保证继电器有足够机械响应时间。静默不会续期，缺帧距末次发布至多 5,002 拍撤销，持续无 ACK 时至多两个发布周期。依赖 PL 时钟正常，完全失钟、外部瞬态和实际退出须独立隔离与实测。上述数值均不能用于判定功率级就绪。

## 开发用离线复跑入口

仓库根目录，PowerShell 7。环境变量 E2_BASE 为原有 E2 本地根目录，AMD_2026_1 为 AMD 2026.1 安装根目录，MC_GCC 为 MinGW gcc.exe 完整路径。使用全新短目录。复用已有回环和旧单项结果。针对整口增量的[主机用例](../../../tests/test_e3_control.py)直接调用 C 服务和双核邮箱，不打开套接字。PL 和时间由主机夹具模拟。[XSim](e3_control_tb.sv)使用实际 AXI、AN706 观察器、PWM 桥和 ADC 模型。

~~~powershell
$base=$env:E2_BASE
$tools=$env:AMD_2026_1
$run=Join-Path $base '.runtime/e3/new'
$e='verification/experiment/e3'
python tests/test_e3_control.py --cc $env:MC_GCC --output "$run/direct"
$env:MC_FOC_DIR=Join-Path $base '.runtime/MotorProtection/hdl/AXU5EV_Experiment_FOC'
$env:MC_AN706_PREPROCESS_LIST=(Resolve-Path verification/experiment/issue91/an706_candidate_sources.list).Path
$env:MC_HASH='663686924'
$env:MC_ID='8388608'
$env:MC_IQ='20132659'
& ./scripts/motor_control_run_rtl.ps1 -Suite an706-e3 -E3Profile 3 -RunDir "$run/sim" -VivadoBin "$tools/Vivado/bin"
& "$e/build.ps1" -Base $base -Candidate "$run/full" -Profile control -Vivado "$tools/Vivado/bin/vivado.bat"
& "$e/firmware.ps1" -Base $base -Candidate "$run/full" -Run app2 -Vitis "$tools/Vitis/bin/vitis.bat"
python scripts/check_a53_ro.py --e3 "$run/full" app2
~~~

原根目录需有 .runtime/ax03b2/vendor_ps/design_1.bd、.runtime/MotorProtection 的正式参数、FOC HDL 和既有 MBDL4_CONTROL BSP/启动模板。沿用本机 E2 的 lwIP 2.2.0 适配。平台从本次 XSA 独立生成。PL 构建核对 J16 全部 16 根信号和 11 个输出驱动。配套检查重读 XSA 内位流、HWH 连线、参数、时钟、时序、路由、启动路径、应用导入源、ELF 架构、运行区间与产物哈希。构建不连接硬件。
