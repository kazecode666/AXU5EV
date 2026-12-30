# E4-5B · app22 通信与 Studio 离线复核

[PR #119 任务书和原始明细](https://github.com/kazecode666/AXU5EV/pull/119) · [app21 基线](../review118/app21/README.md) · [操作说明](../../../../docs/MOTOR_CONTROL_STUDIO_ZH.md) · [app22 清单](manifest.json)

## 现场对时

- 去除 `last_disconnect` 与 `recent_requests` 的重叠后，#3638–3677 共 40 笔，心跳 21、sample 17、诊断 2。心跳本机发送返回的最大间隔 94.874 ms。#3677 排队 0.884 ms，距上一心跳 80.013 ms，发送返回到失败 358.459 ms。界面延迟 0.2 ms 和定时器滞后 22.7 ms 单独统计。旧版 `received=null` 无法判断零字节或半包，主机 sendall 返回也无法证明 A53 收到或执行了命令。
- 只读核对 2026-12-30「03_驱动与 PWM」010–017 的 8 份实验清单及配套文件，16 个文件前后 SHA-256 一致。清单记录固件 `ea188a7` 和 Studio `a2dcefb`，可补充断线后空身份，无法独立复核板上 ELF。010/012 记录同一 21:22:25 超时，013 为 21:32:59.182，014 的 21:35:33 首故障单列。015、016、017 分别在 21:39:22.923、21:44:04.926、21:58:36.912 报超时。015 回零后 iq_ref 约 0.2 A，016 零目标也中断。
- 017 趋势 1006 帧、117.73 s，末帧 tick 11479875000 与 #3676 一致。v_target / v_ref / v 为 10 / 10 / 0 mm/s，iq_ref / iq 为 0.5 / 0.49516 A，FOC 母线 49.095 V。运行截图的 0.5166 A 属于较早时刻。低速停滞已发生，跟踪原因未定，未调 PI、限流或保护。
- Windows System 日志 21:08–21:59:30 只见 Volsnap 33 和 Kernel-General 16。未找到网卡重置事件，不能排除瞬时丢包、驱动或物理链路问题。没有证据确认 #3677 触发 ERR_MEM、故障 11、旧故障 22 或物理停机。

## A53 前台和发送所有权

核对本机 d6 的 `platform/dual/psu_cortexa53_0/net/bsp/libsrc/lwip220/src/lwip-2.2.0`。GEM3 中断交前台服务，`xemacif_input` 与 `sys_check_timeouts` 后按完整行分派。应用发送区 12288 B，有待发回复时 STOP 仍可优先处理。sample、diagnostics 读共享快照（最多 8 次）和格式化 JSON。drive-heartbeat 走同步 A53↔R5F 交换，等待上限 10 ms，STOP 为 50 ms。前台等待会推迟后续服务。PC 同一时刻等一笔回复，沿用约 80 ms 心跳、收完样本后约 100 ms 再轮询、约 350 ms 请求总时限及约 500 ms 控制心跳保护。

GEM `xemacpsif.c` 发送描述符不足时先尝试回收，仍不足会返回 ERR_MEM。`tcp_out.c` 此时保留 unsent。原版 `tcp_write(COPY)` 成功即消费应用缓冲，忽略 `tcp_output` 结果，末段遇阻后可能只剩 ACK 或栈定时器促发。仅 E4 A53 修补这条路径。

- 写入未成功时应用游标不前移。已入队时照常立即输出。仅输出 ERR_MEM 后，在同连接仍有 unsent 且毫秒变化时补推，每刻度至多一次额外尝试。栈排空、断开或换连接清标记。无忙等、重写、重放或自动重连。
- GCC 用实际回调和 FIFO，替代 lwIP、时钟和命令体。基线 3ad3ba1 与非 RO 路径在末段失败后仍待栈服务 2800 B。app22 同刻度 100 轮无额外调用，跨回绕补推两次送完，成功 COPY 仍为 7 次、执行仍为 5 次。另测心跳分包、写入不足、STOP 抢占、中段受阻、持续不足、栈自行排空、换连接及断线。

## 断线取证

原 `diagnostics` 增补 `a53_link` 和 `a53_previous_link`。前者是本连接，后者是最近有请求的已重置连接，保存在 RAM。零 ID 表示尚无记录。诊断自身可占用 `received_id`，`completed_id` 此时指上一笔组装完的回复。两者分别表示已解析 ID、组包完成，均不能替代 TCP 确认。`tx_id` 为最近进入应用发送队列的回复。`ipc_error_id`、`write_blocked_id`、`output_error_id` / `output_error` 定位最近一次对应异常。`retry_output` 标注待补推，`tx_output_mem_errors`、`tx_output_retries` 为该会话的累计次数。对照启动对、会话、请求 ID 和 PC 计时，单次快照可能早于失败，重启会丢失证据。

Studio 每次接收更新首字节和累计字节，记录失败计时，迟到的 CH5 结果仍保留通信明细。意外断开时只向在录 E4 PC 趋势或 Trace 的现有异步归档附加本连接末 20 条以内的请求和状态来源。离线验证含正常分段、发送超时、收 6 B 后超时、0 B 超时、未录制、主动断开、已结束记录不改写、重连隔离及历史摘要。同一失败只报一次，控制器故障和停机证据独立保留。

## 离屏对照

[双向选区](selection.png) · [电流采用和反馈](servo.png) · [速度、q、d 同轴](speed.png)

同机 Windows、相同 Studio Python 环境、Qt offscreen 真控件、localhost 分包、双核 C 逻辑与模拟 PL。基线从 3ad3ba1 导出，仅在测试中插入同一 [measure](../../../../tests/e4_load.py) 探针。各模式零目标、滚动 2 s 窗口、变量表、PC 记录及同一诊断周期，定时约 4 s。拖动由 33 ms Qt 定时器请求，实际投递受事件循环负载影响。表内单位 ms，时间列为中位 / P95（排序后取 ⌊(n−1)×p⌋）。编辑重绘从已投递的移动动作到编辑框下一次 Paint，旧版移动会调值，新版移动选字。曲线耗时为 show_rows 提交，不含异步合成。末列给出参数区与变量表刷新次数及 update_shared 总体单次时间。

| 版本与模式 | 秒 | 记录帧 / 请求 / 错误 | 10 ms 定时器实间隔 | 编辑重绘次数 · 延迟 | 曲线次数 · 耗时 | 参数 / 表次数 · 整体耗时 |
|---|---:|---:|---:|---:|---:|---:|
| app21 电流 | 4.263 | 38 / 88 / 0 | 146.6 / 225.9 | 19 · 90.0 / 148.6 | 9 · 17.9 / 22.8 | 98 / 47 · 4.3 / 7.4 |
| app21 速度 | 4.379 | 38 / 90 / 0 | 152.2 / 214.4 | 20 · 80.1 / 165.1 | 9 · 28.8 / 32.3 | 99 / 47 · 4.3 / 6.5 |
| app22 电流 | 4.129 | 37 / 89 / 0 | 65.4 / 128.6 | 51 · 14.9 / 18.5 | 18 · 18.5 / 24.9 | 87 / 37 · 4.5 / 9.1 |
| app22 速度 | 4.197 | 38 / 90 / 0 | 62.2 / 125.9 | 50 · 12.6 / 19.1 | 19 · 25.6 / 31.7 | 89 / 38 · 4.3 / 6.9 |

基线单独采样中 QPicture.play 48 次合计 0.530 s（剖析窗口 2.070 s）。原过滤器截获鼠标移动并改值，连带草稿同步与重绘。现由 Qt 原生选字，只立即重绘焦点编辑框的选区。缓存坐标轴，合并采样与计时器的重复刷新，避免重写不变单元和重复定位事件。离屏速度模式定时器最长间隔由 418.3 降至 273.3 ms，仍有长帧。交互增益主要在编辑响应和刷新次数，单次曲线及参数刷新耗时并非全部下降。未冻结波形或抽减采样，未调 Windows 电源。桌面输入到物理显示的端到端延迟未测。

### 同一窗口内的通信

完整落入窗口的请求，回包字节包含行尾，B 和 ms 列为中位 / 最大。排队为 started−queued，往返为 received−sent，间隔取相邻 sent 差。跨边界的接收、UI 投递与归档时刻不同，记录帧数可能与窗口内 sample 笔数相差一帧。诊断样本少，仅报告观察值。回环含 PC 调度、格式化、分包与模拟计算，不能据此推断实际 GEM、IPC 时延或现场超时概率。

| 版本与模式 | 请求 | 笔数 | 回包 B | 排队 ms | 往返 ms | 最大心跳间隔 ms |
|---|---|---:|---:|---:|---:|---:|
| app21 电流 | drive-heartbeat | 48 | 2326 / 2326 | 2.44 / 33.18 | 0.74 / 8.48 | 114.062 |
| app21 电流 | sample | 37 | 4592 / 4592 | 3.05 / 55.86 | 2.87 / 36.18 | — |
| app21 电流 | diagnostics | 3 | 2912 / 2912 | 0.99 / 4.00 | 1.55 / 5.57 | — |
| app21 速度 | drive-heartbeat | 50 | 2705 / 2705 | 1.83 / 27.91 | 1.09 / 32.81 | 108.368 |
| app21 速度 | sample | 37 | 4935 / 4935 | 3.02 / 29.81 | 2.98 / 27.55 | — |
| app21 速度 | diagnostics | 3 | 3290 / 3290 | 7.27 / 15.60 | 1.56 / 4.09 | — |
| app22 电流 | drive-heartbeat | 49 | 2325 / 2326 | 1.49 / 15.05 | 1.10 / 26.25 | 106.238 |
| app22 电流 | sample | 37 | 4590 / 4592 | 1.54 / 28.39 | 4.60 / 31.36 | — |
| app22 电流 | diagnostics | 3 | 3317 / 3317 | 4.69 / 18.21 | 3.15 / 9.36 | — |
| app22 速度 | drive-heartbeat | 50 | 2708 / 2709 | 1.47 / 17.48 | 1.20 / 16.77 | 97.45 |
| app22 速度 | sample | 37 | 4937 / 4938 | 1.45 / 15.50 | 3.85 / 31.50 | — |
| app22 速度 | diagnostics | 3 | 3695 / 3699 | 17.60 / 27.53 | 1.78 / 6.25 | — |

## 操作与回环

在波形滚动、变量表刷新和 PC 记录同时进行时，用 QTest 在未聚焦的 id_ref 框双向拖选 `0.125` 中的 `12`，跨多轮样本核对光标、焦点和选区。双击、局部替换、Shift 选区、Delete、退格、清空、负号、小数点、复制粘贴、切焦点均保持草稿，未产生 command。双侧共用精度，整数显示一位小数。鼠标按下和释放之间插入刷新，保留按下状态。

- 「更新给定」首击只发送一次，核对实际参数、decision、采用版本及采样。id 0 → 0.125 → 0 A，采用 0.125 时模拟反馈 0.124846 A。iq 正负 0.125 A 分别回读约 0.12414 / −0.12614 A，再归零。
- 速度初始目标为 0。点「应用上限」后上限 20，目标仍为 0。再点「更新给定」后目标和参考达到 10 mm/s，上限仍为 20。动作序列恰为 LIMIT、SETPOINT。QEP 模拟静止，反馈 0。核对三图七信号、自定义选择跨刷新及两种入口恢复。结束后用实际历史分页读取器查到 0.125 和 10。
- 256 点 Trace 保存、两轮位置 SERVO → HALT → PAUSE、沿用对齐、END、未开记录复用 CH5、位置拒绝/迟到回读、首故障与 STOP 抢占、重连无自动复发、app21 只读和 STOP 均在离线范围。切至位置页后测试等新页收到两帧，原按压中刷新和新鲜度断言保留，产品没有增加延时。

### 定向验证入口

工作树根目录用 Studio 虚拟环境、GCC 在 PATH，`PYTHONPATH=tests;.`、`QT_QPA_PLATFORM=offscreen`，`E4_TEST_PENDING` 指向已审核 P3，测试复制到隔离记录目录。最终两次运行共 9 项通过（1 + 8）。前轮切页即点时曾因读数过期未按下，位置拒绝时也曾错误保留被拒绝的值，已分别调整测试同步和恢复拒绝回退。首故障测试早期一次等待异步归档超过 5 s，原限时复跑通过。失败日志保留在本机 .runtime/pr119。

```text
python -B -m unittest -v test_e42_flow.Flow.test_servo
python -B -m unittest -v test_e4_link test_e4_studio.E4Studio.test_request_progress test_e4_studio.E4Studio.test_disconnect_history test_e4_studio.E4Studio.test_app21_readonly_stop test_e4_studio.E4Studio.test_position_rejected_update test_e4_studio.E4Studio.test_fault_and_stop_preemption test_e42_flow.Flow.test_unrecorded_bus test_e46_scope.Scope.test_live
```

## 配套

- 双核源 [53cdaa9](https://github.com/kazecode666/AXU5EV/commit/53cdaa9f03974b63a6258ed91cf9253118076722)，Studio 源 [0ca95aa](https://github.com/kazecode666/AXU5EV/commit/0ca95aa98412407b095c0af97fa970365f403044)。Vitis 2026.1 用 [firmware.ps1](../firmware.ps1) 的新目录 app22 构建，`scripts/check_a53_ro.py --e4` 校验通过（network 4、control 8 个编译单元）。保留 d6、e4_03（1.179）、schema 8、ABI 和参数指纹。清单中时序沿用 d6。
- 本机 `D:/Project/AXU5EV/.runtime/e4/d6/app22/` 下 A53 为 `network/build/network.elf`，R5F 为 `control/build/control.elf`。核对双 ELF 内源标识、FSBL、BIT、`network/_ide/launch.json` 的 Auto / Manual 相对工作区 ELF 路径。清单 SHA-256 `9732d405ec17e64aaa729ae554ccccaadfb49b0812881fb007d05b7a66f17568`，26/26 匹配，23 项共用输入与 app21 相同。
- 核对 Windows 桌面 `Motor Control Studio.lnk` 的解释器 `D:/Project/AXU5EV/.runtime/studio/venv/Scripts/python.exe`、参数 `-m scripts.motor_control_studio` 和 t11 起始目录。在相同目录和解释器实际导入 `window` 与 `parameters`，指向 t11 与源标识 53cdaa9。未替换入口。

## 回退

保留 d6/app21、双 ELF、[原清单](../review118/app21/manifest.json)及旧版本。app21 现状 25/26 匹配，唯一差异是 `network/_ide/launch.json` 的本地路径格式和 psuInitTclFile。本机 `D:/Project/AXU5EV/.runtime/e4/app21-studio-3ad3ba1/` 内保存原本地副本 `launch.app21.local.json`（SHA-256 前缀 af01c8c7）、按模板还原且与原清单完全匹配的 `launch.app21.frozen.json`（3e26b0e1），及独立 `Motor Control Studio app21.lnk`。入口导入已核对为 3ad3ba1 的 Studio、双核源 ea188a7。

如经授权回退，先核对并保留最新本地配置，按原清单将 frozen 配置用于 app21 工作区，复核全部哈希及双核路径后配用上述独立入口。不要混用单个 ELF。当前桌面入口对 app21 仅观察及 STOP。本次未覆盖 app21，未切换部署。

## 待现场确认

接板、JTAG、下载、上电、运动、实际 STOP 和物理输出、真实桌面鼠标体验、RTL 仿真、Vivado 综合与布局布线均 `NOT_RUN`。待人工审查并另行授权后，按原流程核对双核身份、实际输出与独立测量。在同等记录负载对照电流与速度，核实选区、采用、参考和反馈。若再中断，先保留本次通信明细及实验目录，再比对同一启动对的上次会话诊断、首故障、网卡事件及必要的抓包。另查低速跟踪，不能用离线通过推断现场故障消失。
