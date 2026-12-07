# AN706 T5 · PR #78 R1 验证

[R2 收尾](../r2_followup/README.md)补充零偏回填和操作执行确认。

修订基于初次复审提交 `386ffb6df4aeace9a36ec0c0014cddb340d27754`。覆盖 QEP 反馈资格、系统诊断和记录、Studio 操作流程。[技术审查](https://github.com/kazecode666/AXU5EV/pull/78#pullrequestreview-6210832963) · [Studio 操作要求](https://github.com/kazecode666/AXU5EV/pull/78#issuecomment-7458202697) · [使用说明](../../../../docs/MOTOR_CONTROL_STUDIO_ZH.md#an706-无功率反馈实验)

## QEP 反馈资格

- AN706 的位置和速度需要原实时帧数字接收器就绪、分路资格 bit 3 和共享缓冲请求读回。检查传输完整性、ID 和 tick 连续性。P300 首次合格的帧可能在使能之前的 P0 采样，因此从第二个连续合格槽建立相对位置基准。生成 ERT 沿用原测速窗口，并在输入无效时清除历史。
- STOP 或分路资格丢失后，业务层拒绝发布旧资格的位置和速度。资格恢复时增加反馈段号，位移从新段基准计算，测速重新建立。原始计数、Z 和独立电角仍作数字观测。ERRI、ERRU、聚合停止及 ADC 资格独立于编码器反馈门控。旧 profile 沿用原反馈资格。
- 软件资格依据已看到的 P300 槽和请求读回。小于一槽且未同步记录的锁失、实际 U3/AB 接线、机械零点和真实位移仍需独立验收。QEP 解码、电角和控制调度无变更。

## 诊断、记录和操作

- 默认界面从连接、反馈、参数、零偏标定、编码器观察到 STOP 可在实时页完成。五路表单接收实测物理量，自动量化，检查范围和极性。提交后核对新快照的活动配置、启用位和零偏。三相零偏标定以采样进度和对应活动版本确认成功。系数来源由操作者确认，设备无活动增益数值读回。
- 诊断区分设计属性、控制器缓冲请求、禁止锁存、聚合保护和物理待测状态。读不到 PWM 快速禁止与物理输出时分别给出未知原因。相干的内部 PWM 采用记录提供三相逻辑占空比，同帧 FOC 捕获提供 Ud/Uq 和电流参考。历史快照明确标注。原始字、设备身份和命令回执在高级诊断内。
- 实时趋势及 Trace 可选择 Ia、Ib、Ic、I_sum、Idc、采集 Vdc 和 FOC 用 Vdc。逐通道有效位门控曲线，位移跨反馈段断开。CSV 保存原采样身份、有效位、标定进度、QEP/Z 和活动零偏。旧 CSV 缺字段仍可回放，旧记录保留当时的有效性含义。[趋势 CSV 示例](records/an706_trend.csv) · [Trace CSV 示例](records/an706_trace.csv)

## 回归结果

| 环境 | 结果与覆盖 |
| --- | --- |
| Windows 原生 Qt，100% 与 125% | 各 16/16。断言窗口 DPR 为 1.0、1.25。通过真实 Studio 控件与 GEM3 C 服务，覆盖连接、来源和隔离确认、应用结果、标定进度／完成／取消／拒绝、硬件标定超时和界面等待超时、QEP、趋势、Trace 导出、无效量、过期、STOP、断线和旧记录兼容 |
| GEM3 C 回环 | 7/7。覆盖 AN706、SELFTEST、AN9238 REAL、QEP Debug、连续 512 个主机模拟槽的精确 ACK 和非驱动提交、QEP 正反向和故障观察、锁失及 STOP 后反馈段重建 |
| R5 主机 | AX-04B 12/12，AX-05A 在线 7/7 |
| AMD Vitis 2026.1 Cortex-R5 GCC 13.4.0 | AN706、AN9238、SELFTEST 和 QEP Debug 各 3 个编译单元，使用 Cortex-R5/VFPv3-D16 hard-float、`-O2 -Wall -Wextra -Werror` |

AN706 `ax04b_main.o` 的 BSS 从 128,808 增至 128,840 B，增加部分是反馈段状态。Trace 缓冲仍为 126,976 B。IRQ 函数的静态栈帧为 1,112 B，读取业务样本函数为 64 B，均不含被调函数。对象编译不覆盖链接区域、实测耗时和由完整调用链决定的栈峰值。[机器可读结果](results.json)

本次 Windows 和 GEM3 走真实 C 应用及模拟 PL 寄存器。模拟的参数接受、标定进度和结果用于检查操作流程。生产 RTL 的 1024 帧零偏和 512 槽同帧 FOC/PWM 沿用 T4/T5 证据。[T4 校准](../../an706_t4/r1/calibration_timing.csv.gz) · [T5 RTL](../README.md)

| 窗口 | 100% | 125% |
| --- | --- | --- |
| 反馈与实测参数 | [截图](studio_100/an706-parameters.png) | [截图](studio_125/an706-parameters.png) |
| 三相标定进度 | [截图](studio_100/an706-calibrating.png) | [截图](studio_125/an706-calibrating.png) |
| 标定完成 | [截图](studio_100/an706-result.png) | [截图](studio_125/an706-result.png) |
| 标定超时 | [截图](studio_100/an706-error.png) | [截图](studio_125/an706-error.png) |
| 在线 QEP 与趋势记录 | [截图](studio_100/an706-live.png) | [截图](studio_125/an706-live.png) |
| 无效状态 | [截图](studio_100/an706-invalid.png) | [截图](studio_125/an706-invalid.png) |
| 系统诊断 | [截图](studio_100/an706-diagnostics.png) | [截图](studio_125/an706-diagnostics.png) |
| 高级诊断 | [截图](studio_100/an706-advanced.png) | [截图](studio_125/an706-advanced.png) |

T6 的目标 ELF/链接映射、配套 bit/LTX/XSA/FSBL、最终 STA/DRC/CDC、网表硬禁止检查、板上 IRQ→COMMIT 93.68 µs 预算和实际 ADC/QEP 验收为 `NOT_RUN`。保持已验收的 PL 及 100 µs 控制调度、原 PI 与 FOC，功率硬禁止继续生效。
