# PR #111 第二轮 · P3、独立继电器与 CH5 实测增益

[kazecode666/AXU5EV #111](https://github.com/kazecode666/AXU5EV/pull/111) · `fix/e4-3a-feedback-current-sum` · [首轮 d3/app9](../review111/README.md) · [寄存器与协议](../../../../integration/ps_pl/AX04B_INTERFACE.md#e4-读表与窗口)

**d4/app10 独立标定由操作者在现场判断预充。** 点一次「请求继电器吸合」同时表示本人已核实和本次吸合请求。没有自动预充检测，逻辑回读不能证明触点已闭合。正式功率预充流程不变。以下为离线交付，实物触点和功率均未验证。

## 现场流程

1. 另获授权后按[一键 Debug](../../../../README.md#首次设置一键-debug)和[仅反馈操作卡](../E4_2_ZH.md)核对配套、启动反馈和三相校准。CTRL_EN 直接双高或稳定码 13 后单次 F_Reset 沿用 #110。每次只在 1024 点零偏验收时检查一次三相和 100 mA，此后全阶段只显示和记录。保留 `zero_ma`、1.5 A 单相、±30 mm/s、行程、故障、STOP、看门狗与正式预充 44～50 V。
2. 本轮三相有效后点 **CH5 标定**，开启 PC 趋势。默认测点为吸合后的 P3，DC1+ 对 MOT_GND。首次点 **进入独立标定**，不需要行程零点、CH5 或 ARM。进入、等待、采集、调压、复用均不触发吸合。不能把释放时的 P3 填作 DCIN1+，也不能把约 1.48 V、481 count 或计划电压代作真零或标定值。
3. **操作者本人按经核实的现场方法判断预充完成，无法确认就保持释放。** 确认后点一次 **请求继电器吸合**。分别核对请求、RELCON 逻辑、现场触点，再点 **确认触点已吸合**。ENCON、PWM_EN 和桥臂保持关闭。空载稳定后在约 24 V、36 V 两点拟合，约 48 V 点独立复核，每行只填表读 V 并点 **采集**。可保持吸合连续调压，跳过切换和未稳定段。点 **释放继电器并退出**，核对逻辑关和实物释放，保留三相与测点。再次吸合前须重新判断并点击。
4. 详情补仪表、量程、不确定度、允许误差及依据，P3 另计触点压降上界。填写可区分硬件和量程的测量链标识。复核后 **仅应用 CH5**，核对 G24、B16、掩码、活动与采样版本及原三相。详情中 1 V 只用于第三点的粗筛，不能用于独立吸合判断。配置回读、电压有效、FOC 资格与正式运行许可分开判定。
5. **下一轮**全配会清本轮 CH5。完成三相后选 **复用匹配记录**，核对文件来源、原三点与重算结果，重新复核并仅应用 CH5。已生效无需重复操作。硬件、量程或配套变更须重新核实，旧许可和触点确认不复用。

## 1　人工请求与设备响应

[点击前](precharge.png) · [仅 RELCON、触点待核实](relay.png) · [寄存器回读](rtl.txt) · [输出边沿](relay.csv)

- [R5F](../../../../firmware/r5/motor_control/ax04b/e4_control.h) 的 25/26/27 使用同一 MMIO 实现，移除了主机专用吸合函数。实时偏移 `0xd0` 写 1 进入、3 请求、0 退出。读 bit0 模式、1 请求、2 本次人工许可、3 逻辑输出。另核对 `0x58`，触点仍用 19 现场确认。命令 26 的 revision 为当前三相 cal_version。A53 透传，R5F 拒绝空、过期或重复请求。校验后写 `0xd8=1`，确认 `0xd0=5` 后再请求，逻辑输出成功时为 15。退出读 0。A53 保持连接归属和心跳，重连不重放。
- [实时端点](../../../../hardware/axu5ev/motor_control/rtl/axi/ax04b_realtime_axi.sv)直接检查三相、QEP、双高、单相阈值和 IRQ 应答。独立模式持续禁止正式输出，禁止 CLEAR/ARM 和参考提交。[观察器](../../../../hardware/axu5ev/motor_control/rtl/top/ax03c_an706_observer.sv)只给 RELCON 增加独立支路，正式分级、FOC 和 PWM 逻辑保留。[板级连接](../../../../hardware/axu5ev/motor_control/bd/adc.tcl)仅连接 AXI 的 `ch5_relay_o` 与观察器 `ch5_relay_i` 这条独立请求线，已删除原接低的外部预充输入。许可和请求分开，单独写许可不能吸合。模式外写许可无效。模式内写 `0xd8=0` 立即清许可、请求。STOP、驱动故障、失联或退出撤销，重入不沿用。后续可在 PS 与 Studio 更新许可条件。
- Studio 记录人工操作、命令响应及 RELCON 逻辑回读。独立模式 flags bit5 表示本轮人工许可，bit6 为触点人工核实。趋势在该模式记录 `e4_ch5_manual_permit`，正式流程的 `e4_precharged` 留空。无预充勾选框、弹窗或压差输入。CH5 测量本身仍要求独立第三点复核。

### 现场判断依据与未落实项

- 核对[本地图纸与手册版本](../app3/CH5_ZH.md#核对测点)、[测点](../review109/CH5_ZH.md#测点与换算)以及 [J16](../../../../hardware/axu5ev/motor_control/constraints/j16_ax04b_real.xdc)。手册图 3-8、3-10、3-15、3-17 与 motor_driver_60V-V1.1 对照，P3 在 R90（47 Ω）电源侧，CH5 在 DCIN1+ 侧。J16 输入只有 QEP 和 ERRI/ERRU。两根故障线没有压差或触点信息。CH4 的 U9 位于 DCIN1+ 到 DCIN1，不能直接给出含分压旁路的 R90 总电流。
- **最简依据**　现场方法须在同一驱动板、电源、负载及接线条件下经过核实，具有操作者可观察、可复现的完成标志，能反映电容侧已充足且符合允许合闸条件。例如经独立验证、能区分正常充电结束与预充支路开路的现场指示。释放时的 P3 单侧电压、只等固定时间、双高无故障或待拟合 CH5 名义值均不足以单独作证。
- **尚待现场核实**　现有记录没有说明该现场方法的具体完成标志、适用条件或异常时如何识别。独立预充及触点反馈均未接入。无法核实就不点击。这里不指定等待秒数、首次合闸压差或额外填表。真实触点、空载稳定段及 P3 实测数据仍待现场确认。

## 2　实测增益

`0xcc` 和 `u_q24` 保持工程名义值 51200。全配只接收掩码 7/15，清 CH5 资格。独立 `an706-bus` 接收通过复核的正有符号 G24、B16，写入 CH5，不动三相。T10 按 `Udc = (N − B16 / 65536) × G24 / 16777216` 换算，结果舍入至 Q24，半值取偶。原码相对偏置在 [−0.5,0) 的无效标志沿用，不能由此获得电压或运行许可。

PL 扩展帧 [129:98] 冻结活动 G24，R5F 从 `0xd4` 与同槽版本和掩码一起读取。A53 发布 `e4.bus_gain_q24`，趋势导出 `e4_bus_gain_q24`。Studio 核对活动增益、偏置、版本、换算值和可用的 FOC 值，错增益触发配置异常 24/12。撤销时 G24 和 B16 清零，版本推进，三相保留。

| 合成样例 | 结果 |
|---|---|
| (24 V, 7864)、(36 V, 11796)、(48 V, 15729) | G24 51202、B16 0。第三点拟合 +3.051882 mV，量化 +2.973676 mV，回读 48.002974 V |
| 合格低增益 | 51189 下发并回读。另用 51189、B16 6586368、N 15729 验证 RTL 取偶至 800007286 Q24 |
| 故意错写与超差 | 请求 51189、夹具实写 51190，首因 24/12，不保存。第三点复核超差时不提交 |

[默认页与 P3 取点](p3.png) · [测量详情示例（合成直测）](ch5-details.png) · [活动增益回读](gain.png) · [双核与 Qt 记录摘录](loopback.json)

## 3　重采失败后的配对

[表单](../../../../scripts/motor_control_studio/ch5_form.py)绑定每行表读、均值、窗口、测点和已填测量条件。改值或取点失败解除该行配对，保留其他行。允许采后补资料，复核时核对三组证据。重勾复核不能恢复缺失窗口。补采成功后整体替换。

## 4　损坏记录与复用

[存储](../../../../scripts/motor_control_studio/ch5_store.py)先在同一目录写临时文件，关闭后原子改名。逐文件读取，提示跳过的损坏文件及实际载入来源，只恢复同链、量程、配套与重算结果均匹配的记录。测试包含较新的 B 损坏、A 可读，错误链无匹配，以及重新复核后在新一轮应用原测量结果。

## 离线验证与重放

| 层级 | 范围与结果 |
|---|---|
| [XSim 2026.1](rtl.txt) · [RELCON 边沿](relay.csv) | 现用观察器、实时 AXI、T10、FOC 与 PWM。AXI 主机和 AD7606 使用模型。先取一拍，重放 1023 次零流累加输入。测试台使用与 R5F 相同的 AXI 写入顺序，不注入自动预充信号，不强制输出。模式外写许可被忽略，进入后无许可直接请求仍读 1，写许可读 5、再请求读 15、退出读 0。禁止 ARM/驱动和六路脉冲。许可撤去、STOP、ERRI、IRQ 未应答均释放，恢复不自行吸合。随后在同一回放核对 51202 到 FOC，10 次正式启动与故障场景，保持段中断 0 次。 |
| [R5F IRQ、双核 C 邮箱](mmio.txt) | 正式控制与 MMIO 调用，无 `E4_HOST_TEST`。主机替代 BSP 和寄存器，注入原码、许可写拒绝/撤销、超时和错写。12 个直接场景、双核断连与换代、应用与撤销通过。主机回环的 FOC 没有匹配的同槽采获，该字段保持无效，FOC 使用的电压另由 RTL 验证。 |
| Studio | 42 项计算、取点、归档与导出测试，2 项握手，2 项界面与启动检查，6 项 Qt 与双核 C 流程通过。合成三点、低增益错写、名义增益、历史游标、负半码和正式流程各自覆盖。正式流程只在测试内模拟台架许可，±100～200 mA 的瞬态及持续三相和未单独触发停机。 |
| 初次失败 | 第一次 RTL 测试把 800007286.5 期望为 800007287，修正为 T10 规定的就近取偶 800007286 后通过。本地失败日志保留在 `.runtime/e4/review111b/x1`，中间通过版在 `x2`，最终手动请求版在 `x3`。未改生成算法、模型、参数或约束。 |

`loopback.json` 摘自两次 Qt 记录的手动请求、命令响应、`e42.ch5_checks`、复用与保存事件及趋势行。51202 的版本 3、4、5、8 依次是应用、撤销、再应用、新轮复用。夹具的原始输入与有效系数换算分离。独立模式结果不作为实板触点证据。

## 配套工程

- d4 实时端点与 BD `6f60128e6e3ac0e9a1bedce8b67b25ee39cab8ba`，手动请求固件 `1de6acbf99c083abc61bb441836d75a30ff9d678`，Studio 与本轮配套源码 `0330b9478cb2959eab1b3592aefeb033291cecbe`。
- d4 旧接低方案在布局布线前停下，保留 8 份模块检查点。原 `synth_1` 子任务在刷新 BD 时未能读取旧版 design_1.v，未参与交付。Vivado 更新实时模块时报告端口删除告警，核对该端口即 `ch5_precharged_i`。重新验证并生成 BD，核对实际生成的 design_1.v 与 HWH，独立请求由实时 AXI 送观察器。综合网表包含 ch5_mode_reg、ch5_permit_reg 和 ch5_request_reg。使用 `synth_manual`、`impl_manual`，复用 6 个未变模块和缓存的 SmartConnect，只重综合实时 AXI 模块与顶层，尝试载入 d3 routed DCP 时 Vivado 报 12-29181，BASIC 许可不支持增量实现。保留 d4 优化检查点，移除增量参考后按常规布局布线。常规路由已生成完整检查点与完成标记，但任务状态沿用移除增量参考时的 Out-of-date，常规脚本因此未进入导出。核对综合状态有效、优化检查点与备份 SHA-256 一致、各步完成标记和时间顺序、硬件源文件不变后，重新打开该布线结果。在同一设计上运行仓库报告、引脚与时序核对，直接写出 BIT、LTX 及带 BIT 的 XSA。重放可在新目录按[完整构建](../../../../simulation/MotorControl/README.md)执行，不需要 d3 增量参考。
- [部署证据](deployment.txt) · [app10 清单](manifest.json)。布线后从 J16 RELCON（A11）反查到独立模式、反馈、许可和请求寄存器。155443 条可布线网络全部完成，路由错误 0。WNS / WHS / WPWS 分别为 +0.175 / +0.010 / +4.000 ns。J15 25/25、J16 16/16、ADC 输入输出及总线偏斜检查通过。DRC 告警 797 项与 d3 分类和数量一致，含 DSP 流水级建议与调试核告警。CDC-15 的 4 项在 dbg_hub。方法学报告仍有 11 个 J16 输出缺外部延时约束、11 项 LUT 异步复位及 2 项 XDC 搜索效率告警。时序余量仅适用于现有约束。
- 工作区 `D:/Project/AXU5EV/.runtime/e4/d4/app10`。FLOW → network → Debug → Open Settings 选 `MBDL4_E4_Unified_Auto`，备用 `MBDL4_E4_Unified_Manual`。双核同源且无 E4_HOST_TEST，A53_0 network.elf 入口 0x10000000，R5F_0 control.elf 入口 0x3C。schema 6、ABI 0x45340006、App 0x45344106、PL 0x45345004。清单 26/26 哈希通过，XSA 内 BIT、独立 BIT、一键项 BIT 逐字节相同。
- 旧 app7 和 d3/app9 配套、原启动项及实验数据保持原样。两套旧工程各 30 个文件与本轮开始前一致，app7 的本地启动项此前已按现场需求定制，与其历史发布清单不同。桌面 Studio 从 t11 启动，本次在禁止 socket 连接的环境验证启动及回退目录。未启动 Debug、连接实机、下载、上电、确认预充或物理触点。P3 标定、实板 PWM、控制实时性和功率实验均为 `NOT_RUN`。Draft 待复审。

[构建命令](../../../../simulation/MotorControl/README.md) · [测试台](../rtl/e4_control_tb.sv) · [Qt 场景](../../../../tests/test_e42_flow.py) · [双核场景](../../../../tests/test_e4_pair.py)

```powershell
# 在 t11 根目录选新的输出名。主机验证使用已有 formal 参数、Studio 解释器和 MinGW。
$p = 'D:/Project/AXU5EV/.runtime/e4/d4/package'
$env:MC_AN706_PREPROCESS_LIST = (Resolve-Path verification/experiment/issue91/an706_candidate_sources.list).Path
$env:MC_FOC_DIR = (Resolve-Path "$p/hdl/AXU5EV_Experiment_FOC").Path
$m = Get-Content "$p/motor.json" -Raw | ConvertFrom-Json
$env:MC_ID = $m.values.id_q24
$env:MC_IQ = $m.values.iq_q24
$env:MC_HASH = $m.pl_hash
$env:E4_I_TRIP_Q24 = $m.values.trip_q24
$env:E4_U_Q24 = $m.values.u_q24
./scripts/motor_control_run_rtl.ps1 -Suite an706-e4 -RunDir .runtime/e4/review111b/replay -E4ZeroReplay
$env:QT_QPA_PLATFORM = 'offscreen'
$env:PYTHONPATH = 'tests;.'
$env:PYTHONUTF8 = '1'
$env:PATH = 'C:/ProgramData/MATLAB/SupportPackages/R2026b/3P.instrset/mingw_w64.instrset/bin/;' + $env:PATH
$py = 'D:/Project/AXU5EV/.runtime/studio/venv/Scripts/python.exe'
& $py tests/test_e4_control.py --cc gcc --params .runtime/e4/r13/profiles --cases zero-cross cal-sum feedback-sum feedback-gain formal-sum ch5-relay ch5-stop ch5-loss ch5-timeout ch5-denied ch5-fault precharge --output .runtime/e4/review111b/irq
& $py tests/test_e4_pair.py --cc gcc --profiles .runtime/e4/r13/profiles --output .runtime/e4/review111b/pair
& $py -m unittest -v test_ch5 test_ch5_form test_e42_recording test_e4_handshake test_e42_ui.Interface.test_controls test_e4_studio.E4Studio.test_default_ack_fault_new_feedback
& $py -m unittest -v test_e42_flow.Flow.test_ch5_measured_gain test_e42_flow.Flow.test_ch5_lower_gain_and_wrong_readback test_e42_flow.Flow.test_ch5_relay_only test_e42_flow.Flow.test_independent_bus test_e42_flow.Flow.test_fractional_zero test_e42_flow.Flow.test_power_current_sum
```
