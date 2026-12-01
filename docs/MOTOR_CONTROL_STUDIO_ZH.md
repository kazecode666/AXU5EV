# AXU5EV Motor Control Studio

Windows 桌面上位机通过 GEM3 TCP 操作无功率候选。启动时保持断开。SELFTEST 是内部自测，REAL IO 用于采集实机输入且保持功率硬禁。已运行的候选模式由固件报告。

## Windows 启动

在仓库根目录安装到本地虚拟环境，再运行启动脚本。

```powershell
python -m venv .runtime/studio/venv
.\.runtime\studio\venv\Scripts\python.exe -m pip install -r scripts/requirements-motor-control-studio.txt
.\scripts\start_motor_control_studio.ps1
```

使用 Python 3.10 或更新版本。Studio 使用 PySide6 Essentials 和 pyqtgraph，也可通过 `-Python <路径>` 使用已有环境。连接默认 `192.168.50.10:5002`，可按实验网实际设置修改。没有实板时可启动本机 C 服务／模拟 PL，窗口通过“离线回环”标识。

```powershell
.\scripts\start_motor_control_studio.ps1 -Demo SELFTEST
.\scripts\start_motor_control_studio.ps1 -Demo REAL
```

演示使用 PATH 或本机 MATLAB 支持包里的 GCC。也可用 `-HostCompiler <gcc.exe 路径>`。该入口编译并运行主机夹具，生成文件留在 `.runtime/studio/demo/`。

## 加载候选

| 用途 | 候选（位于 `.runtime/experiment/final/`） | Vitis 启动项 |
| --- | --- | --- |
| 无功率内部自测（旧版对照） | `GEM3_Control_SELFTEST_R01` | `Motor_Control_GEM3_SELFTEST_NoPower_R01` |
| Issue #44 timing（SELFTEST、复用 PR61 硬件） | `P61_TIMING_R02` | `Motor_Control_GEM3_SELFTEST_P61_Timing_R02` |
| PR61 无功率内部自测 + dq | `GEM3_Control_SELFTEST_P61_R01` | `Motor_Control_GEM3_SELFTEST_P61_NoPower_R01` |
| 真实输入、功率硬禁（B6-1） | `GEM3_Control_REAL_IO_R03` | `Motor_Control_GEM3_REAL_IO_NoPower_R03` |

“实验准备”页核对本地候选并生成 XSDB 辅助文件。也可通过命令行生成到新路径。

```powershell
.\scripts\start_motor_control_studio.ps1 -Prepare SELFTEST -Output .\selftest_no_power.tcl
.\scripts\start_motor_control_studio.ps1 -Prepare REAL -Output .\real_io_no_power.tcl
```

生成脚本时只读取本地文件。SELFTEST 选 Issue #44 timing R02，REAL 选 B6-1 R03。经现场授权后使用对应 Workspace 的专用启动项，在 R5_0 入口暂停时手动下载配套 bit 和执行 PS–PL 初始化，再手动继续 R5_0。[REAL IO 分段首板步骤](../firmware/r5/motor_control/FIRST_BOARD_REAL_R03_ZH.md) · [Issue #44 timing 候选](../firmware/r5/motor_control/IRQ_TIMING_ZH.md)

## 运行与回读

PR61 的 A/B/C 验收先用 Studio 完成 STOP、校准、CURRENT 选择与确认、CLEAR 和 ARM。断开 Studio 后再用 CLI 采 A、执行单次 START、采 B/C 并显式 STOP。Studio 和 CLI 不并发连接。用业务 sample 的 `mode` 核对实际运行。[实板验收记录](../coordination/reports/motor_control_gem3.md#pr61-无功率-current-实板验收)

- 在 SELFTEST，先点 **STOP 停止**，选择电流、速度、位置或对齐模式并提交相应给定，再点“确认选择”。清除故障并核对 CLEAR 后，显式申请 ARM，再执行 START 或“开始对齐”。运行给定单独提交。IDLE 通过 STOP 进入。模式下拉框编辑拟提交的模式，状态区显示固件已选择和实际运行的模式。
- 命令响应显示接受、拒绝或等待原因。展开“给定传递详情”，分别核对控制模型已读取的给定编号、PL 已接收的给定及当前使用的给定。连接和重连只读取身份、状态及观测。
- REAL IO 禁用运行和驱动复位。零偏校准会请求打开 J16 共享控制／反馈缓冲。满足 R03 首板指南的现场前提后，暂存两路本机实测的非零有符号 Q24 ADC 增益，再在真实零电流条件下显式发“零偏校准”。
- 图表按 PL 50 MHz 的 tick 绘制约 10 Hz 业务量。时间窗可切换为 10、20 或 60 秒，默认 20 秒。切换仅调整图表视野，保留最近 60 秒的显示缓存。通道可选，无效值、断连和新会话保留数据边界。“暂停绘图”保留当前波形，仍可切换时间窗。STOP 始终位于顶部，在当前请求返回后优先发送。在途请求超时时连接中断，需重新核对设备状态和 停机命令响应。

### 读全局监视栏

四个页签共用窗口底部的在线反馈栏。它直接显示最近在线 sample 的 A、B、C 三相电流和 Id、Iq（A）、实际速度（mm/s）与实际位置（mm）。C 相按 Ia 与 Ib 之和取负计算。暂停绘图、切换页签和打开历史文件时，底栏继续接收原有 GEM3 轮询。操作消息独立显示在底栏上方。

有效零值显示为 `0.0000`。三相电流需要 ADC 组及 current_valid，dq 需要 DQ 组，速度和位置分别需要 PS 组及对应有效位。无效组、空值或非有限值显示“—”。在 REAL 功率禁止状态下，Id、Iq 可以同时显示“—”。

“等候”表示尚无本次连接的新样本，或刚收到无有效采样。约 10 Hz 轮询下，PC 单调时钟连续 0.75 秒未见新 tick，底栏会在下一次界面刷新时显示“过期”并清空读数。重复收到同一帧不会续期。断线立即清空，重连后从新会话读取；PL 时间重启后使用新段首帧的有效组。

### 查看波形与统计

历史趋势 CSV 需保留 Studio 原始表头，包括各通道的 `*_valid` 列。重复列名、缺少必需列或有效位不是 0/1 时会提示读取失败并保留先前的视图。通道有效位为 0 或数值留空时，该通道样本不参与曲线和统计。dq 图没有有效样本时，图题显示“当前无有效 dq 数据”。

主窗口顶部显示固件 profile、最近匹配帧的实际模式、故障输入判定和原始故障字。在线状态沿用底栏的过期规则。悬停 GEM3 TCP 状态可查看候选身份。在“控制状态”中展开“给定传递详情”，可核对给定传递和生效情况。“拟选择模式”只编辑下一次请求。

默认上下两图显示三相与 dq 电流。在波形工具栏可直接暂停、选择时间窗、恢复视野和开关统计。**通道与预设**可切到三相、dq、速度与位置或五图总览，并可单独隐藏通道。图题内的彩色图例对应曲线，给定用虚线，反馈用实线。Ud/Uq 为控制器计算电压。

- 横轴默认以本次会话或记录首帧为零点。勾选“原 PL 时间”按原 tick 换算为秒。滚轮缩放、拖动平移；手动调整横轴后，各图保持同一时间范围。单独缩放纵轴时，横轴继续跟随。“恢复视野”重新跟随时间窗并自动调整纵轴。
- 单击图中采样时间范围，竖线选中最近样本，下方显示该图可见通道的值及单位。无效通道显示“—”。在实时运行中可先暂停绘图再读数。
- 勾选“当前视野统计”，用底部下拉框选择通道。结果以当前可见时间区间内的有效独立帧计算，包含样本数、均值、总体标准差（分母 N）、RMS、峰峰、最小和最大。断点、无效值和重复轮询同一帧均不参与重复计数。统计同样适用于实验记录页打开的 Trace。
- 低频轮询通常跨过多个控制帧。程序核对 50 MHz tick 和采样 ID 的增量关系；身份不连贯、无有效采样或趋势间隔超过 0.35 s 时断线显示。若 PL tick 倒退并开始新时间段，旧游标、读数和手动视野立即清除。暂停期间保持空图，继续绘图时跟随新段。CSV 仍逐条保存原始响应，含重复帧。

### 读取反馈标定结果

实时运行页的“反馈标定”定位到左侧增益及反馈区。“读取 ADC 数据”与系统诊断共用手动请求。按读取时间和读数编号核对 A/B 原码、Q16 换算的零偏（count）、本帧 OTR、校准累积计数、标定状态和编号。零偏在各自校准完成后显示。A、B 相电流及按 Ic = −(Ia + Ib) 计算的 C 相 按同帧电流有效性显示，单位为 Apeak。连续趋势见右侧三相图。

REAL 的两路实测增益输入有符号 Q24 整数，换算为 A/count 时除以 2²⁴。暂存响应只确认固件收到的两个整数，界面标注“来源未验证”。已应用值需依据独立标定记录核对。正式 R03 校准前确认两路带符号增益来自实测，并按现场步骤核对 J16 空置、真实零流、独立参考和物理隔离。[REAL 首板步骤](../firmware/r5/motor_control/FIRST_BOARD_REAL_R03_ZH.md)

点 **A/count ⇄ Q24 换算**，选择输入单位，分别输入 A、B 两路的数值。A/count 乘以 2²⁴ 后就近取整，恰好半整数时向远离零的方向取整。预览同时显示非零 signed int32 和量化后的 A/count。例如 −0.00390625 A/count 对应 −65536。换算只在本机进行。用于校准时，需自行核对实测来源，在主窗口填写并显式暂存。

## 实验记录

- **PC 实时趋势 CSV** 在“实时运行”页点击“开始保存趋势”，选择新文件。Studio 逐行保存现有约 10 Hz 样本响应，原样写入 PL tick、sample_id 和 groups，并记录有效标志、带单位的电流、电压、位置、速度及参考值。无效值留空。暂停绘图或切换时间窗时继续记录。点击“停止保存趋势”、断线或关闭 Studio 时结束当前文件。CSV 可用于较长的低频趋势记录，独立于显示缓存和固件 Trace。
- **固件 Trace** 在“实验记录”页依次“开始记录”“读取状态”“结束记录”“下载 NDJSON”。既有固件最多保留 256 条，每至少 2 ms 尝试读取最近帧，连续满窗约 0.5 s，具体间隔以 tick 为准。下载按两帧分批进行，中断保留 `.partial`。可打开已完成 NDJSON 回看和导出 CSV，保留捕获 ID、原始 tick、采样 ID、有效组及有效标志。记录元数据保留跳过、重复及不连续状态。
- **回看历史趋势** 在“实验记录”点“打开记录…”，选用 Studio 保存的 PC 趋势 CSV。每页最多读取 400 行，用“上一段”“下一段”翻页。跨页沿用段内相对时间，PL tick 重启另起时间段。曲线和视野统计使用本页有效独立帧，重复帧跳过，断点保留。页内可切换时间基准、选择通道、读游标或查看统计。文件名、时间段和页码显示在图上方。
- **导出波形 PNG** 先打开 PC 趋势 CSV 或 Trace NDJSON，选好预设、通道和视野，再点“导出波形 PNG”。图片以当前记录绘图区的两倍像素尺寸输出，包含图例、坐标轴及单位，保留当前可见的游标和统计。

## 系统诊断

点击“读取诊断数据”查询一次。页首显示读数编号、读取时间和距读取时刻的间隔。设备模式标签说明 REAL IO 的禁止设计，诊断页另列上次 PL 读回。PWM_EN、RELCON、ENCON 电平为高或 REAL IO 的 F_Reset_n 为低时，页首提示停止实验并核对候选。向下滚动可查看各项读数。PL 诊断数据、R5 最近处理的采样和 PWM 生效记录按各自来源显示。在线位置、速度与窗口底栏使用同一业务数据。

- **驱动与输出状态** 分列 PWM_EN、RELCON、ENCON、F_Reset_n、CTRL_EN。CTRL_EN 开启同时影响 U2 控制输出和 U3 反馈输入，复位信号低有效。核对 R5 缓冲请求、PL 输出逻辑和现场实际引脚状态时，按各自来源判断。
- **驱动故障** 分列 ERRI、ERRU 和 STOP 原因。REAL 缓冲关闭且两端读回条件相符时，显示输入不可判定及控制器判定。缓冲开启时显示 R5 读取的低有效输入判定。接线、实际电平和驱动故障原因需现场证据。
- **编码器反馈** 显示诊断读取时的有符号计数、Z 标记、非法跳变及数字编码器电角。未见 Z 时锁存位置与时间为空。REAL 物理反馈需现场核对，算法有效的零值只能作为控制器读数使用。FOC 控制角在“PWM 与电压输出”另列。
- **电流采样与校准** 分两路显示 ADC 原码、零偏、OTR 和校准。增益换算及暂存仍从实时运行页操作。
- **实时控制与通信** 显示 PL 诊断读数和 R5 最近处理的采样编号与时刻，以及 IRQ、ACK、COMMIT、overrun、reject 的累计和增量。overrun 在旧事件未及时应答而新事件被丢失时增加。只有两次诊断读数的采样编号、时间和计数可以比较时才显示增量。断线、无有效采样或检测到 PL 重启后重新建立比较基准。
- **PWM 与电压输出** 以名义 100 MHz 显示整载波周期和上下管开通死区。内部 PWM 使用许可独立读回，区分禁止、部分许可、全部许可及未知。PWM 比较值的生效记录一致时才显示计算占空比。FOC 参考值编号与控制角均按同帧捕获显示。Ud/Uq 为 FOC 计算值，物理占空比、死区、电压和实际引脚电平须现场验证。

勾选“高级诊断”，可复制完整诊断 JSON（含原始 80 字）或最近一条命令响应。设备身份与原始诊断字段并列显示。[字段来源与有效性](../verification/experiment/motor_control_studio/issue71/FIELD_MAP_ZH.md) · [V2.2 Windows 回环](../verification/experiment/motor_control_studio/issue71/README.md) · [GEM3 通信协议](../integration/r5_ethernet/MOTOR_CONTROL_GEM3_ZH.md)

在本机回归时为夹具选用一个新输出目录。

```powershell
.\.runtime\studio\venv\Scripts\python.exe tests/test_motor_control_studio.py --output .runtime/studio/recheck -v
```
