# B6-4 REAL IO QEP 动态反馈排查

## 现有 R03 证据

现场记录中，手动移动时 QEP 累计、Z 锁存与非法跳变都为 0。用 Python CSV 和 MATLAB R2026b Update 1 独立重读本地原始趋势 `motor_control_REAL_IO_trend_20261130_145428.csv`。157 行均为组 3，位置和速度的有效位均为 1，位置和速度均为 0。本次分析保留原文件。算法有效位表示控制链收到符合其条件的样本，物理 ABZ 通道的变化需另有证据。截图报告中的 `word78[11:7]=0x18` 是 PL 逻辑回读。`IO_CONTROL=1` 与 `CTRL_EN=1` 分别代表请求和硬件描述逻辑的计算结果。截图 `FAULT=0x03` 表示控制器按两路低有效反馈为故障处理。它与 U3 输出、共地、实际引脚电压及 MBDL4 的故障原因仍需现场对应。初次 J16 静态验证仅覆盖 QEPA。[Issue #70](https://github.com/kazecode666/AXU5EV/issues/70) · [R03 离线索引](../../verification/experiment/ax04b/real_r03_offline.json)

本机读取的是 R03 实际构建目录 `.runtime/experiment/ax04b/b6_r03/hardware` 的 BD、综合源列表和布线报告。构建基线为 `f077881ea203401cf01c29cd226c85160541559c`。独立分支基线 `d82c9614d881a54b9cea64322e1f3ba139ff4e0e` 相对于 R03 的 QEP/ADC/AXI RTL 及 R5 生成源一致。MATLAB MCP 通过 `Simulink.MDLInfo` 确认隔离检出中的实机模型为 1.173，未加载或保存模型。R03 实际 BD 设置 `ENCODER_FEEDBACK=1`、`TEST_ABZ=0`、`TEST_INPUT=0`、`AX04B=1`。未覆盖的 `ENCODER_INITIAL_COUNT` 取 RTL 默认值 0。J16.12/.13/.14 分别连到 QEPA/B/Z，布线后管脚 F12/E13/E14 为 LVCMOS33。观察器挂 PS `pl_clk0`（布线报告周期 20 ns），低有效复位来自 `rst_pl0/peripheral_aresetn`。CDC 例外终止在 3 个 ABZ 和 2 个故障同步器的第一级 D。核对的是 FPGA 的约束与连通关系，J2/FC26 和实际电平待现场辨识。[J16 约束](../../hardware/axu5ev/motor_control/constraints/j16_ax04b_real.xdc) · [CDC 约束](../../hardware/axu5ev/motor_control/constraints/j16_ax04b_cdc.xdc)

R03 最终候选的 bit/LTX/XSA 与原布线导出逐项相同。XSA 包内 bit、Vitis 平台导出 XSA 及启动项目录中的 bit 副本与候选相同。R5 ELF 为小端 ELF32，FSBL 为小端 ELF64，历史启动检查另验证了 ELF 架构与入口。R03 的 LTX 记录单核 UUID `7AE3A892EF9156C397CEF9A000C42F3C`，四探针为时序标志、P0 ID、采用目标和 PWM 调试总线，缺少 ABZ/计数探针。

**R03 启动项复查差异。** 归档启动检查为 `OFFLINE_STARTUP_CHECK_PASS`。11 月 30 日本机用该版检查器重新读当前启动项，得到 `first-wait launch initialization flags differ from the checked route`。现有启动项的 `programDevice=false`、A53 FSBL 和 R5 stop-at-entry 设置仍在，`bitstreamFile` 已填入，归档检查器要求该字段为空。字段指向的 bit 内容与 R03 匹配。本次保留启动项和构建原件。该差异是本地启动元数据的复查结果，尚无证据将它与 QEP 零计数相联系。

## 逐层观察

| 边界 | 观察位置和预期 | 若偏离预期 |
| --- | --- | --- |
| J16 → 同步 | FPGA 输入按 Gray 环变化。同步器两级使用 QEP 时钟。静止可以停在任意 AB 相位。 | 输入不变时，核查读头至 MBDL4、DB15/J2、FC26、公共地、U3 供电、电平和共享 OE。先做逐路电气检查。 |
| 稳定滤波 → QEP | 两个一致的同步样本后接受。首次 AB 只建立相位。正序 00→01→11→10→00 每步 +1，反序 -1，模 2³²。双位跳变记非法但不计位移。Z 上升锁存计数和 tick，Z 维持高位时不重复锁存。 | 有输入活动而 sync/filter 不变，核对复位、相位持续时间及边沿质量。非法计数增长时保存输入与滤波输出同窗数据。 |
| QEP → 选帧 | `sample_encoder` 在 ADC 采样边缘保留更新前计数，`pair_meta` 带上原 ID/tick。在 P76 的早期反馈可读 ID、tick、count、illegal、ready 和故障字。 | 实时计数变化但早期反馈不变时，按 `P0 ID/tick` 核对 `frame_count`，注意边界上新计数到下一帧才出现。 |
| 诊断快照 | `BEGIN` 冻结样本。字 3–5 为 ID/tick，16 为 signed count，17–20 为 Z count、Z tick 和非法计数，字 2 bit 10 表示已见 Z。字 32/33 是编码器 Q32 弧度角，字 39 为 30000 count/电周期。字 78 记录输出逻辑。 | 读完整冻结快照并保存序号，按 ID/tick 匹配。FOC 控制角依赖参考侧的固定角和偏置，不能代替编码器角。 |
| R5 → Studio | R5 接收同一早期帧，扩展模 2³² 计数。位置比例 0.001 mm/count，51 点具有 50 个 100 µs 间隔，速度以 5 ms 差分。Studio 在线波形读取匹配的 PS 字段并应用位置/速度有效位。 | 早期计数变化而业务量不变时，读取同 ID/tick 的 `sample`，核查 `position_valid`、`speed_valid`、历史填充和帧跳变。未恢复有效时保留原因与快照原值。 |

ADC 转换和 R5 调度持续运行，单凭 IRQ/ACK/COMMIT 增量无法定位 ABZ。ERRI/ERRU 进入功率禁止和故障路径；ABZ receiver 仍由同一时钟采样。R03 在 `TEST_ABZ=0` 时直接选择外部 ABZ。模拟管脚输入与现场 U3 实际传输分开验证。[实时接口合同](../../integration/ps_pl/AX04B_INTERFACE.md) · [在线合同](../../integration/ps_pl/AX05A_ONLINE_ZH.md)

## RTL 联合验证

在 Vivado 2026.1 XSim 中复用 AX-04B 联合 testbench 与 R03 观察源清单，参数为 REAL、AX05A observation 和 REAL_QEP。独立 scoreboard 由原始异步刺激的时间序列和 Gray 环索引计算预期，再逐周期检查实时计数、非法计数、ready、Z 锁存和冻结帧。用实际 AXI 读回早期反馈与诊断。模拟包含非零静态上电相位、Z 上电为高、短间隔正反 Gray 环、1.2 ms 静止、方向反转、无符号零双向回绕、同边缘 Z 与 AB、短于滤波要求的单样本脉冲、非法双位、计数接受与 P0 同边缘、ERRI/ERRU 单独或同时拉低及恢复、CTRL_EN 开关、STOP 和复位。每周期保持 REAL IDLE、F_Reset_n 高和外部功率输出低。模拟包含不同异步相位与理想数字输入。实际信号完整性、亚稳态概率和最小外部脉宽仍由物理条件决定。

```powershell
.\scripts\motor_control_run_rtl.ps1 -Suite ax04b-chain -Ax04bMode REAL -Ax05aObservation -RealQep
.\scripts\motor_control_run_rtl.ps1 -Suite ax04b-chain -Ax04bMode REAL -Ax05aObservation
.\scripts\motor_control_run_rtl.ps1 -Suite ax04b-axi
```

XSim 动态通过 646,794 项检查，107,568 个接收周期、23 个选帧，8 正向步、5 反向步、1 非法事件、1 Z 锁存及 1 次 P0 同边缘。既有 REAL 联接 210,603 项、SELFTEST 联接 210,599 项与 AXI 866 项通过。动态套件保留诊断角度与冻结帧的比对，既有联接另检查内部 FOC 控制角选择和 PWM 采用。在这些输入条件下，未复现实验中“FPGA 输入变化而计数始终全零”的现象。实物的第一处失配仍待沿上表逐段观测。

开启调试 RTL 的同一刺激通过 861,952 项检查，另核对独立 ABZ 采样副本、接收器 sync2、ILA 总线的计数、Z、控制与选帧事件。运行命令是在动态测试命令上追加 `-QepDebug`。调试候选的现场使用以布线后报告与成套启动验收通过为前提。[调试候选与现场指南](../../firmware/r5/motor_control/FIRST_BOARD_REAL_QEP_DEBUG_ZH.md) · [本轮验证索引](../../verification/experiment/ax04b/real_qep_b6_4.json)

## R5 host 与 GEM3

既有 R5 MMIO host 夹具用原固件和模型 1.173 的生成 C 执行 7 个在线场景。新增 REAL QEP 场景在 IDLE、两路故障置位和电流无效时驱动计数跨零并反转。51 帧历史第一次完整时测得 +10 mm/s，下一段 50 个间隔后得到 −20 mm/s 和 −0.075 mm。逐帧核对 0.001 mm/count。非法计数增量使位置与速度无效，恢复帧重新填充测速历史。在线 API 比对诊断计数、采样 ID/tick、匹配的 PS 业务量，同时验证无合格 FOC 控制帧时编码器角仍可独立读取。同 ID、错一 tick 的快照缺少 PS 组。复用既有 GEM3 C 服务 TCP 回环，4/4 通过。主机角度测试使用固定 Q32 字，30000 count/周期的计算由动态 RTL 套件独立检查。

```powershell
$cc = 'C:/ProgramData/MATLAB/SupportPackages/R2026b/3P.instrset/mingw_w64.instrset/bin/gcc.exe'
python verification/experiment/ax04b/run_r5_runtime_test.py --online --cc $cc --output .runtime/experiment/ax04b/issue70_host_new
python tests/test_motor_control_ethernet.py --cc $cc --output .runtime/experiment/ax04b/issue70_tcp_new -v
```

## 独立调试候选

`REAL_IO_QEP_DEBUG_R01` 配套文件位于 `.runtime/qep/REAL_IO_QEP_DEBUG_R01`，启动项 `Motor_Control_GEM3_REAL_IO_QEP_Debug_R01`。使用 Vivado/Vitis 2026.1。新候选以 R03 REAL、AX-05A dq 和模型 1.173 为基线，只加入 QEP 观察逻辑并在该候选替换 ILA 探针。将 A/B/Z 另行做两级采样作为输入观察，避免直接把异步输入送入 ILA。该观察路径不馈入计数器和控制路径。控制接收器既有同步器、滤波、计数与角度算法保持原样。

| 检查 | 本次结果 |
| --- | --- |
| 综合、布线、导出 | `AX04B_BUILD_PASS REAL`，154,287 个可布线网络全部完成，无路由错误 |
| 布线后 STA | WNS +1.912 ns、WHS +0.010 ns、WPWS +4.000 ns，时序失败端点和未约束内部端点为 0 |
| CDC 与管脚 | J16 十六路 LVCMOS33 核对通过。ABZ 现有接收器与独立观察各有三条两级 CDC-3 路径。异步输入例外止于第一级。调试中心仍有四条 CDC-15 警告，最小总线偏斜裕量 +19.515 ns |
| DRC 与资源 | 0 错误、0 严重警告，保留 R03 已有警告类别。80,901 / 117,120 LUT，94,960 / 234,240 FF，48.5 / 144 BRAM tile，447 / 1,248 DSP |
| 探针与配套启动 | 单 ILA，四探针为 24/32/32/128 位。HWH 和 LTX 的信号、位宽、时钟连接核对通过。XSA 内嵌 bit 与外部 bit 一致，重新构建的 R5 ELF 和 A53 FSBL 通过 `OFFLINE_STARTUP_CHECK_PASS` |

旧 R03 实例和新 ILA 的 UUID 相同，识别调试候选以成套文件及探针信号和位宽为准。初次 Vivado 集成未发现宏内声明的观察端口，保留失败日志，使用恒零未接线的生产端口定义和全新工程复验。Vitis 首次在长 worktree 路径下遇到 BSP 编译路径限制。将已通过布线后审计的六个配套文件复制到短路径，并逐文件核对内容后重建通过。构建与报告见验证索引。实物运行和采集待现场执行。[验证索引](../../verification/experiment/ax04b/real_qep_b6_4.json) · [启动、触发和停机步骤](../../firmware/r5/motor_control/FIRST_BOARD_REAL_QEP_DEBUG_ZH.md)

## R1 反馈使能修订

R02 的 GEM3 `qep-feedback enable` 仅用于独立无功率调试。固件在 IDLE、未 ARM、无待处理 STOP、PL 处于禁止态时写入共享缓冲请求，并完成寄存器回读。它保留原 ADC/ABZ 和位置速度路径。校准、故障清除、启动、对齐、给定与复位命令在 R02 均被拒绝。STOP、PL 复位和匹配启动的初始 STOP 均撤销请求。禁止位及 F_Reset_n 的电气状态仍需现场直接测量。R03 不支持此入口，CALIBRATE 仍须两路实测增益。

R02 只重新编译 R5 应用。R01 路由、bit/LTX/XSA、平台、FSBL、BSP 保留。R02 默认路径从干净终端验证通过。新增主机回环覆盖两路故障、无标定、IDLE、请求成功、命令拒绝、STOP 回读和 STOP 阶段拒绝使能。RTL 回归再次检查同一位流逻辑下 STOP、复位、F_Reset_n 和功率硬禁止。

静止端点可比对 ILA 与诊断计数。ILA 内部可以观察从 P0 到配对、发布的相对时序。由于探针无每帧 ID/tick，ILA 至 GEM3 的动态同帧为 `PARTIAL`。现场仍待沿原始输入到业务样本逐层定位。板上执行、J16 动态、功率运动和动态 SDF 均为 `NOT_RUN`。[R02 指南](../../firmware/r5/motor_control/FIRST_BOARD_REAL_QEP_DEBUG_ZH.md)
