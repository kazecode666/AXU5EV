# AN706 无功率实验操作说明

本指南针对 AXU5EVB-E J15 上的 ALINX AN706，以及 J16 反馈接口。按顺序完成独立采集、GEM3 在线观察、五路换算、QEP 验证。每段均在对应接线和现场步骤获准后进行。功率级、直流母线和电机动力线保持断开。停止后断电再改变接线。[#74 任务书](https://github.com/kazecode666/AXU5EV/issues/74) · [J15 接口与常规电气检查](../../../hardware/axu5ev/an706/README.md)

## 候选与文件检查

| 阶段 | 本地工作区 | 配套文件 |
| --- | --- | --- |
| A 独立采集 | `.runtime/adc/AN706_CAPTURE_R03` | `hardware/an706_capture.{bit,ltx,xsa}`，XSA 内的 PS 初始化和单个 `capture_ila` |
| B 无功率控制 | `.runtime/an706_control/R01` | `hardware/ax04b_an706.{bit,ltx,xsa}`，`vitis/ax04b_realtime/build/ax04b_realtime.{elf,map}`，`vitis/ax04b_platform/export/ax04b_platform/sw/boot/fsbl.elf`，`vitis/ax04b_platform/hw/sdt/psu_init.tcl` |

A 走独立 ILA 原码读回，PS 负责时钟和复位。这一阶段无需下载 R5 应用。B 使用配套的 A53 FSBL 和 R5_0 应用。Studio 的 **实验准备** 只列 SELFTEST 和 AN9238 REAL IO。AN706 的 A、B 均从本节的校验入口启动。B 在启动后才连接 Studio。

B 的 Vivado 工程保存在 `.runtime/experiment/final/GEM3_Control_REAL_IO_AN706_R01/hardware/project`。交付目录使用较短的路径以便 Windows 工具链构建 A53 BSP，硬件三件套保持字节一致。

实验前在仓库根目录核对匹配项和哈希，生成两个 XSDB 脚本。输出目录使用新名字，可用于之后的多次同候选上电。

```powershell
$a = '.runtime/adc/AN706_CAPTURE_R03'
$b = '.runtime/an706_control/R01'
$startup = ".runtime/an706_startup_$(Get-Date -Format yyyyMMdd_HHmmss)"
python scripts/check_an706_candidates.py --capture $a --control $b --output $startup
if ($LASTEXITCODE -ne 0) { throw 'AN706 文件校验失败，停止启动流程' }
(Resolve-Path -LiteralPath $startup).Path.Replace('\', '/')
```

确认 `AN706_BUNDLE_CHECK_PASS`，保存 `candidates.json` 和实际输出目录。检查器对照仓库的已验收清单核对二进制、PS 初始化、链接 map、Vitis 启动项及布线报告。校验失败时根据报错核对原件和路径后再运行。新构建或重新导出可能改变 map、启动项和其他文件的字节内容，须独立验收。重新迁移原件后，在新目录复跑校验以更新脚本中的绝对路径。[候选 SHA-256 清单](../../../verification/experiment/an706_t6/results.json)

下文 `source` 使用上一步打印的实际绝对目录，路径用正斜杠并加双引号。用本次生成的 `prepare_capture.tcl` 或 `prepare_control.tcl`。`source` 只定义过程，确认成功后另执行相应过程。首次启动以及改变接线、候选或脚本路径后重新核对。每次上电保持同一 JTAG 链只接一块目标板。

## A. 断电插接与独立采集

1. 将 SW1 置于该板的 JTAG 启动状态（板卡指南为 `0000`）。保持 J16 空置。在断电条件下核对 AXU5EVB-E 与 AN706 型号、针 1、排针到位、5 V/3.3 V/GND 对应及电源短路或反向供电风险。确认 AN706 配置为并行、±5 V，核对 VDRIVE、参考地以及 CH6–8 的未用输入处置。
2. 用开发板自身电源启动。使用已运行的本机 `hw_server`，或先启动一个本机服务。打开 `xsdb.bat`，在 `xsdb%` 提示符逐条运行。根据 `jtag targets` 和 `targets` 确认唯一板卡、PL 及 A53_0，再执行示例最后两行。替换示例目录为本次实际输出。

   ```tcl
   connect -url tcp:127.0.0.1:3121
   jtag targets
   targets
   source "D:/Project/AXU5EV/.runtime/an706_startup_20261207_153000/prepare_capture.tcl"
   an706_start_capture
   ```

   过程依次执行 A53_0 的 `psu_init`、PL 的 `fpga -file`、A53_0 的 `psu_ps_pl_isolation_removal` 和 `psu_ps_pl_reset_config`。核对每步回执。任何错误或厂商初始化超时均停止本段并保存 XSDB 输出。Hardware Manager 连接同一已配置器件，关联 A 的 `an706_capture.ltx` 并刷新。
3. 约 30 ms 上电等待后分两次观测。普通满速用 2048 点、50 MHz，名义窗口为 40.96 µs，短于 100 µs 槽间隔。以 `probe0[22]` 上升沿触发，触发点 256，检查 CONVST、同步 BUSY、CS、RD、锁存 FIRSTDATA、通道号和发布事件。在另一轮用 Basic Capture 将 `probe0[26]` 高电平设为存储限定，并用该发布位触发，采集跨槽的发布记录。用 `probe1` 的 tick 差换算时间，正常相邻槽相差 5000 tick。限定后的相邻行代表满足条件的事件，横轴索引不能直接换算为每行 20 ns。

| A 探针 | 位域 |
| --- | --- |
| `probe0` | 31 采样槽，30:28 错误码，27 有效，26 发布，25 ADC RESET，24 RD_n，23 CS_n，22 CONVST，21 同步 BUSY，20 锁存 FIRSTDATA，19:17 通道索引，16 字锁存，15:0 锁存 DB |
| `probe1` | 95:32 转换槽 tick，31:0 槽编号。独立候选编号每槽加 1 |
| `probe2` | 128 位发布字。低 16 位是 CH1，最高 16 位是 CH8。每字按有符号二补码读出 |
| `probe3` | 由低到高分别为 CONVST、超时、读取错误、跳过计数，各 32 位 |

4. 用万用表测实际输入端低压参考。依次用 0 V 及已知低压改变单一通道，确认顺序、正负号和码变化，保留原始 ILA 波形与 CSV。±5 V 量程名义码宽为 10 V / 65536，单路改变时只用对应通道的有效帧计算斜率。核对 `frame_error=0` 和连续帧身份，等待期间的跳过单列。持续 BUSY 超时、FIRSTDATA 错位、饱和或串路时停测并保留回执。ILA 观测数字时序，模拟精度与带宽需独立仪器。

## B. 启动无功率控制候选

1. 使用 B 的 Vitis 工作区启动 **Motor_Control_GEM3_AN706_NoPower_R01**。保留 J16 空置，开发板单独供电。等待 A53_0 FSBL 完成，Vitis 下载配套 ELF 并将 R5_0 停在入口。
2. 在 **Vitis 本次 Debug 使用的 XSDB Console** 中逐条执行。先核对当前会话仍连接同一器件且 R5_0 暂停在入口。使用本次检查器输出的路径替换示例。

   ```tcl
   targets
   source "D:/Project/AXU5EV/.runtime/an706_startup_20261207_153000/prepare_control.tcl"
   an706_load_control_pl
   targets
   ```

   过程选择 PL 并装入 B 的 bit，再选择 A53_0，载入配套 `psu_init.tcl`，执行 `psu_ps_pl_isolation_removal` 和 `psu_ps_pl_reset_config`，最后选回 R5_0。只有在 Vitis 确认 FSBL/ELF 成功、XSDB 初始化无错、收到 `Matched PL initialized` 且 R5_0 仍停在入口后，才从 Vitis 手动 Resume。任一步报错、超时或目标不符，保持暂停并保存日志。需要观测时关联 B 的 `ax04b_an706.ltx`。
3. PC 与 GEM3 接隔离实验网，PC 可设 `192.168.50.20/24`，板端默认 `192.168.50.10:5002`。启动 `.\scripts\start_motor_control_studio.ps1`，看到 **AN706 · 仅反馈测试，电机不可运行**。首读核对 ADC 诊断 schema 2、AN706 profile 3、应用标识 `0x41585205`、接口 `0x41584201`、未 ARM、反馈请求关闭。需要 CLI 原始 JSON 时先断开 Studio，再分别保存 `version`、`status`、`diagnostics` 和 `sample` 输出。[Studio 操作说明](../../../docs/MOTOR_CONTROL_STUDIO_ZH.md#an706-无功率反馈实验)
4. 用 `realtime_ila` 分段检查时序。8192 点、100 MHz 的名义窗口为 81.92 µs，本候选无存储限定。两次均以 `probe0[0]` 的 P0 上升沿触发，其余位不比较。

   - **槽前段**将触发点设为 1024。观察 P0、发布/IRQ（IRQ 在 P300，约 6 µs）及 P2500 PWM 谷值（约 50 µs）。内部参考有效且确有采用时，核对谷值、采用标志和采用序号。无功率条件下，遥测可有效而 FOC/PWM 参考无效。
   - **槽后段**将触发点设为 6144，以触发前约 61.44 µs 查看上一槽后半段，包含其谷值和 P4984 预算所在的区间。以 `probe1` 槽编号标注各次捕获。实际 PS→PL `COMMIT` 判定边沿没有引出。结合诊断前后 `irq_frames`、`exact_ack_count`、`overruns`、`commits`、`rejects` 的差量，以及带帧身份的 `commit_result`、接受版本和目标核对回执。两次捕获和计数仅用于分段观察及异常判断。实际接受相位仍须专门的同帧现场测量，93.68 µs 是预算。[诊断字段](../../../integration/ps_pl/AX05A_ONLINE_ZH.md) · [P300 到 P4984 的仿真证据](../../../coordination/reports/ax03c_an706_t4_r1.md)

| B 探针 | 位域 |
| --- | --- |
| `probe0[5:0]` | 由低到高为 P0、发布帧、IRQ、活动参考有效、禁止、故障 |
| `probe1`、`probe2` | P0 槽编号、活动参考目标 |
| `probe3[25:0]` | 25 pending、24 PWM 采用、23 PWM 内部邮箱接受、22 started、21 峰值、20 谷值、19:6 PWM 计数、5:3 内部低边、2:0 内部高边 |
| `probe3[106:26]` | 106:94 C 比较值、93:81 B 比较值、80:68 A 比较值、67:36 PWM 活动序号、35:29 许可、28:26 高边请求 |

内部 PWM 探针用于数字时序，J16 物理电平由仪器独立确认。B 的 ILA 不含原始 A/B/Z。QEP 在线核对使用 Studio 或诊断读回，需要沿物理反馈链定位时另按 QEP Debug R02 指南切换。

## C. 五路测量与标定

1. 断电确认低压接口及标注。核对 AN706 SMA 屏蔽和 MBDL4 ADC 接口 25/26 端子的模拟参考地。仅连接经核对的 **ADC 输出**。需要用传感器时，按已确认的驱动板辅助电源规格接 24 V 辅助供电，直流母线与电机动力保持断开，确认三相真实零流。电流传感器标定需要独立可追溯的电流参考和每路实测极性。缺参考时先完成原码记录，把安培值标为待测。

   | AN706 | MBDL4 ADC 接口 | Studio 参数 |
   | --- | --- | --- |
   | CH1 | pin 1 · CH1_IA_ADC | A 相零偏与 A/count |
   | CH2 | pin 2 · CH1_IB_ADC | B 相零偏与 A/count |
   | CH3 | pin 3 · CH1_IC_ADC | C 相零偏与 A/count |
   | CH4 | pin 4 · IDC1_ADC | 母线电流零偏与 A/count |
   | CH5 | pin 5 · VDC1 | 母线电压零偏与 V/count |
   | CH6–8 | 预留 | 按实物手册处置，记录时只保留原始字 |

2. 输入实测系数并勾选对应通道，用多个已知参考点分别计算 `Δ参考量 / Δraw`。0 V 输入可验证 ADC 数字零码；电流传感器的零偏以实际零电流原码为准。Vdc 此阶段可核对接近 0 或经确认的独立安全低压参考。禁止把直流母线高压端或 MOT_GND 接至 AN706。电压通道增益须为正，名义 VDC1 倍率只作对照。保留所有原始参考值、增益单位和符号。
3. 点 **应用参数**，确认实测来源。三相都启用后，点 **三相零偏标定**，确认真实零流与隔离。完成时核对三相自动回填、活动零偏及有效性。取消发生在提交之后时，界面会保留已生效零偏；若结果未知，先同步控制器的三相生效零偏，随后再应用参数。检查 Idc 只作观测，采集 Vdc 与 FOC 同帧使用值分别显示。真实 Vdc 为 0 时允许显示有效 0 V；若 FOC 使用值无效，留空。
4. 在趋势中选择 Ia/Ib/Ic、I_sum、Idc 和 Vdc，记录每种接线和参考状态。底栏的无效值以“—”显示。采集原码、有效位、零偏、控制用 Vdc 分栏保存。用实验记录中的短程 Trace 下载 NDJSON，并保留 PC 趋势 CSV 和 ILA 图。为每个工况创建新文件。

## D. QEP 反馈与结束

1. 获准后先核对 J16 电平和信号方向。确认 J16 输出侧、J2 功率与控制线已在驱动器端物理断开。只接经验证的 A/B/Z、必要的故障反馈和参考地。按 J16 接口板规格确认低压电平转换，严禁将 5 V、差分输出直接接到 FPGA 3.3 V 输入。共享请求 `CTRL_EN` 会同时作用于 U2 输出和 U3 输入，电气隔离据实际接线和测点确认。
2. 点 **开启编码器反馈** 并确认隔离。建立连续资格后位置从本次反馈起点计算，速度在原 50 槽窗口建立后显示。安全行程内手动小幅正反移动，记录实际位移、两方向计数、非法跳变和通过 Z 时的锁存。名义尺度为 0.001 mm/有效计数和 30000 有效计数/电周期。独立电角仅作数字读数。真实方向、机械零位和电磁相位需另行核实。[AN706 T5 接口与资格](../../../coordination/reports/ax03c_an706_t5.md)
3. 点击 **STOP 停止**，保存请求接受和实际停止确认、`rt_ctrl_enable=0`、`armed=false` 与 `stop_pending=false` 的回读，检查位置速度清空，人工确认共享缓冲恢复禁止。若从未接通或当前缓冲已关闭，ERRI/ERRU 可不可判定；按分路资格和聚合保护分别记录。有状态不符、接线异常、方向错误、重复非法跳变或断线时停止该段并保留记录。按断电顺序退出。

## 切换候选

先停止当前会话，保存记录，并确认反馈请求已撤销。独立采集 A 结束时关闭采集会话并断电。所有切换均在板卡和相关辅助电源断开后核对接线。重新上电时确认 SW1 仍走 JTAG，按目标候选加载成套文件并检查身份。

| 目标 | 切换要求 |
| --- | --- |
| AN706 A ↔ B | J15 保持 AN706。切换后选本候选的启动过程、bit、LTX 和初始化，B 从配套 Vitis 启动项进入并在首次启动时保持 J16 空置。 |
| AN9238 REAL IO R03 | 断电拔下 AN706，更换为 AN9238。Studio 实验准备选 REAL IO，使用 R03 的专用工作区和同套 `ax04b_real.*`、FSBL 与 ELF。[AN9238 R03 步骤](FIRST_BOARD_REAL_R03_ZH.md) |
| QEP Debug R02 | 断电拔下 AN706。可按专用指南保持 J15 空置，使用 R02 的 Vitis 应用和其指定的 R01 REAL 硬件/平台。确认 J2 控制输出物理隔离，再接 J16 已验证的反馈。[QEP Debug R02 步骤](FIRST_BOARD_REAL_QEP_DEBUG_ZH.md) |
| SELFTEST timing R02 | 断电移除实机 ADC/驱动接线，通过 Studio 实验准备选择 SELFTEST，使用其配套位流和应用。[SELFTEST timing 步骤](IRQ_TIMING_ZH.md) |

本阶段离线验证包括约束、控制调度、匹配产物与无功率逻辑。实际输入性能、五路实测增益与极性、QEP 电气、实际 R5F IRQ 至 COMMIT 时限及功率运动均为 `NOT_RUN`。93.68 µs 是调度预算。
