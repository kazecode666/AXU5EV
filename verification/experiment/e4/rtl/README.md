# E4-1 · PL 控制链与快速封锁

[XSim 波形](wave.svg) · [J16 逻辑边沿与帧号](e4_wave.csv) · [定向激励和断言](e4_control_tb.sv) · [观察器](../../../../hardware/axu5ev/motor_control/rtl/top/ax03c_an706_observer.sv) · [实时端点](../../../../hardware/axu5ev/motor_control/rtl/axi/ax04b_realtime_axi.sv)

本页只说明 XSim 2026.1 的逻辑结果。测试台用 AXI 主机依次发请求，操作者确认、42000 拍对齐、速度窗和连续停稳判断见 [R5F 主机验证](../control/README.md)。RTL 用缩短的状态切换场景检查实际采用和引脚逻辑，全程按 50 MHz 控制时钟、100 MHz PWM 时钟、每 5000 个控制时钟一帧推进。J16 电平、驱动板响应、电机和 ARM 时延实测均为 `NOT_RUN`。

## 关键帧

禁驱动 `.runtime/e4/rt2`（PL 1590645093）完成 56,789,040 次断言检查，零次 PWM 启动。离线 `.runtime/e4/rt1`（PL 407093923）完成 61,355,459 次断言检查，正常段三次、独立异常窗七次 PWM 启动。计数包括逐时钟检查。两套均由 ADC 模型连续提供完整 1024 帧零流转换。取证使用 `.runtime/e4/host` 中的 PL 输入，两套参数值、各 29 个生成 FOC 源文件逐字节内容与 PL 指纹均已对照复跑用的 `.runtime/e4/ert175`。XSim 不编译 R5F 模型。手写硬件见 [76a1b4c](https://github.com/kazecode666/AXU5EV/commit/76a1b4c304ea9b6d7e9f66333a202f41ab4fafab)。

[两套仿真标记与边沿摘录](xsim.txt)按测试台事件和原始 P0 帧号整理。正常段只吸合一次。1041 至 1042、1048 至 1049 退级时检查 RELCON 的每个下降沿，均未掉电。阶段 7 记录对应 PWM_EN 上升后的逻辑，实际 PWM 首脉冲另记。

| RTL 帧 / 相位 | 事件 | CTRL_EN | RELCON | ENCON | PWM_EN |
|---|---|---:|---:|---:|---:|
| 1032 / P313 | CH5 有效 0 V，三相零偏已完成 | 1 | 0 | 0 | 0 |
| 1034 / P317 | 独立 ARM | 1 | 0 | 0 | 0 |
| 1035 / P1 | 继电器请求采用 | 1 | 1 | 0 | 0 |
| 1036 / P1 | 驱动允许 | 1 | 1 | 1 | 0 |
| 1037 / P669 | 对齐 PWM 允许 | 1 | 1 | 1 | 1 |
| 1041 / P0 | 退出对齐，六路封锁 | 1 | 1 | 1 | 0 |
| 1042 / P1 | READY | 1 | 1 | 0 | 0 |
| 1044 / P1 | 速度使能 | 1 | 1 | 1 | 0 |
| 1045 / P669 | 速度 PWM 允许 | 1 | 1 | 1 | 1 |
| 1048 / P0 | 暂停，六路封锁 | 1 | 1 | 1 | 0 |
| 1049 / P1 | 带电待机 | 1 | 1 | 0 | 0 |
| 1051 / P1 | 位置使能 | 1 | 1 | 1 | 0 |
| 1052 / P669 | 位置 PWM 允许 | 1 | 1 | 1 | 1 |
| 1055 / P0 | 结束实验，六路封锁 | 1 | 1 | 1 | 0 |
| 1056 / P1 | 撤 ENCON | 1 | 1 | 0 | 0 |
| 1057 / P1 | 撤 RELCON | 1 | 0 | 0 | 0 |
| 1057 / P326 | 完全禁止 | 0 | 0 | 0 | 0 |

![E4 同帧 J16 逻辑和过流封锁](wave.svg)

## 接口

E4 使用 AN706 和 MBDL4 原接口。定义 `E4_CONTROL` 才启用扩展。保留 E1/E2 的单向阶段和 E3 的独立逻辑。默认 `E4_I_TRIP_Q24=0` 把六路 PWM、PWM_EN、ENCON、RELCON 固定为 0，反馈缓冲和受限复位仍独立可用。E4 启动时核对硬件身份、指纹、dq 限幅和阈值。HWH 中的 E4_HASH、E4_THRESHOLD 与编译常量不同，或阈值不在 (0, 2 A] 时，PL 不接受 CLEAR 或 ARM。

| 实时偏移 | 读回定义 |
|---|---|
| 0x00 / 0x60 / 0x6c | PL ID `0x45345001`，参数指纹对应的 PL 标识，相电流阈值 Q24。 |
| 0x58 | 位 2:0 为阶段，位 3 为 PWM_EN，4 为阶段许可，5 为零偏已完成，6 为复位脉冲有效，7 为复位受理翻转位。按位掩码判断，禁止把翻转位当作驱动已经复位。 |
| 0x70 / 0x74 / 0x78 | 首次电流保护原因（0 无，1 达到阈值，2 无有效三相），sample_id，绝对峰值 Q24。无效样本的 0 不代表零流。STOP 和失去 ARM 不覆盖，合格 CLEAR 或全局复位才清除。 |
| 0x7c / 0xc0 | 与原帧一起冻结的 CH5 电压、三相有符号和，单位分别为 V、A，Q24，和超范围则饱和。必须结合有效位并在精确 ACK 之前读。 |
| 0xc4 | 位 2:0 为各相有效，3 为 CH5 有效，4 为标定进行中，5 为零偏完成，6 为 CTRL_EN 逻辑，7 为 F_Reset_n，8 为标定异常，9 为配置被拒，14:10 为实际通道掩码，15 为本帧电流封锁，31:16 为零偏样本数。 |

CH5 读数有效与 FOC 同帧 12–60 V 窗口分别判断。预充和触点情况不由 PL 推断。CTRL_EN 关闭时 ERRI/ERRU 不可判读。正常驱动须持续双高。仅在人工排除故障、上层确认、连续反馈一致、已退出驱动且禁止态时，向**观察器** 0x134 写 `0x46525354` 可请求一次低脉冲。同一缓冲会话不能续期或重触发。逻辑宽度 5000 拍，标称 100 µs，STOP 可打断。关闭缓冲前留 8 个 PL 周期让控制信号先回空闲。

## 顺序与保护

- 参考字 6 的 bit8 是有序退级标记。原 bit1、5、4 分别给出 PWM 请求、ENCON 和 RELCON。AXI 在 P0 原子采用，观察器只在 P1 接收明确的单步退级。保持阶段可继续置位，前进必须清除。位 3 仍须有效，位 7 隔离请求只能用于阶段 0。控制器每帧仍须提交下一份参考。
- 7→3 时 P0 先撤 `ref_arm`，`auto_inhibit` 令 PWM_EN 与全部六路同时为低。P1 清 `producing`。只有本次明确退级允许这一预期的禁止，不豁免上帧的 P2510 PWM 回执、错序、丢帧、STOP、母线或快速联锁。3→1 后只保留继电器，R5F 在 READY 仍逐帧更新。1→0 清阶段许可，R5F 核对后才撤销 ARM 和 CTRL_EN。
- 比较器在同帧三相均有效时并行检查绝对值，任一相达到门限即封锁。绝对值先在 32 位计算，再饱和到 27 位，覆盖最小负数。任一相失效在结果到达后禁止，缺失整个结果最晚在 P300 检出。观察器发出的封锁直接到最终 PWM 和 AXI 撤权链，不依赖软件中断。短 ERRI/ERRU 另走异步禁止。若下个 P300 前已撤掉缓冲，不能根据无效读数推断是哪一路引脚。
- AD7606 模型本组激励下，P274 生成核输出，P275 观察器登记。相电流越限时 P276 六路、PWM_EN、ENCON、RELCON 均低，P285 CTRL_EN 低。从生成核有效到禁止为两拍约 40 ns，从观察器登记到禁止为一拍约 20 ns。外部采样保持、ADC 转换总误差、布线与引脚传播、缓冲和驱动关断、硬件限流、实际电流衰减与滑行距离均未实测。
- 每次从阶段 3 请求 7，首次 P300 阶段已经是 7，PWM_EN 仍为 0。此激励 P669 出现许可，P2500 谷值采用本帧比较值，首个非零输出在 P2550，即谷值后 100 个 PWM 时钟。每个桥臂双向换相空白均为 100 个 PWM 时钟，标称 1 µs。启动、暂停和恢复均用相同断言，未用低速遥测推断。
- `high_210` 和 `low_210` 分别为上、下桥三位，最高位在左。CSV 的 `frame` 为本次仿真的帧序号，`sample_id` 为 PL 计数，每帧模 2³² 加 500。标记 `adopted` 表示 P300 后读完回执的时点。列 `last_peak_q24` 在登记后下一负沿更新，`result` 行仍是前次峰值，读取越限实测码用紧接的 P276 行及锁存寄存器。波形电流按每帧回执取值。

## 验证边界

- [三相峰值独立单元](../../../../simulation/MotorControl/peak_tb.sv) 用定点码精确覆盖三相、两种极性和阈下 1 LSB、等号、阈上 1 LSB 共 18 点，以及 `INT32_MIN` 和无效相。只有这个独立单元直接施加内部定点数。整链用 [AD7606 引脚模型](../../../adc/an706/ad7606_model.sv) 提供原码，使用 T10 预处理与原生成 FOC。CH4 满码只影响观测，三相任一满码则触发失效。
- 先核对复位不续期、STOP 打断复位及三相 1024 点零偏，再验证 CH5 为 0 V 时校准结果可读且 FOC 禁止。禁驱动包另在 CH5 合格时由 AXI 直接请求 CLEAR、ARM、继电器参考，检查全部被封锁。离线电流回落激励用 CH1–3 原码 +3、−2、−1，峰值 174546 Q24（约 10.4 mA）。这里只验证最后一个零给定 PWM 帧和输出切换，软件连续停稳判据在主机执行。
- 独立故障窗 `fault_1` 为 C 相 −433 码，锁存峰值 25192806 Q24（约 1.5016 A）。`fault_2` 为 C 相正满码，锁存无效原因 2。两项均跨 STOP 查首因、帧与读数，随后用新合格帧 CLEAR，再单独 ARM。`fault_3` 在撤 PWM 后立即 STOP，`fault_4/5` 分别在运行中给 ERRI/ERRU 低脉冲，`fault_6` 未带退级标记，`fault_7` 在 READY 缺失下一次 P0 参考。各项均核对最终禁止与无自动恢复。
- `-E4ZeroReplay` 仅用于开发排错。它在禁止态向生成校准核重放第一份合格零流转换的输入选通 1023 次，仍由生成核累积与提交。该选项不参与完整 1024 帧的时长和波形取证。

## 复跑

从仓库根目录执行。先按 E4 交付说明准备禁驱动和 `offline-only` 两套参数，以下路径对应本地样本。每次选择未使用的输出目录。测试仅调用 xvlog、xelab、xsim。离线候选不会交给综合或板卡工具。

~~~powershell
foreach ($profile in 'formal','formal_test') {
    $run = (Resolve-Path ".runtime/e4/ert175/$profile").Path
    $env:MC_FOC_DIR = "$run/hdl/AXU5EV_Experiment_FOC"
    $env:MC_AN706_PREPROCESS_LIST = (Resolve-Path verification/experiment/issue91/an706_candidate_sources.list).Path
    $c = Get-Content "$run/motor.json" -Raw | ConvertFrom-Json
    $env:MC_ID = [string][int]$c.values.id_q24
    $env:MC_IQ = [string][int]$c.values.iq_q24
    $env:MC_HASH = [string]$c.pl_hash
    $env:E4_I_TRIP_Q24 = [string][int]$c.values.trip_q24
    ./scripts/motor_control_run_rtl.ps1 -Suite an706-e4 -RunDir ".runtime/e4/check_$profile"
}
python verification/experiment/e4/rtl/plot.py .runtime/e4/check_formal_test/e4_wave.csv .runtime/e4/check_formal_test/wave.svg
~~~
