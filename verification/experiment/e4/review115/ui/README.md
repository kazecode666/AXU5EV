# Studio 五模式离线验收

本页记录 d5/app16 的 Qt 操作结果。实机、上电、JTAG 和实际 PWM 输出均为 `NOT_RUN`。带蓝色说明栏的图来自真实 Qt 控件，经本机 TCP 回环进入 A53、R5F 和生成的控制代码。PL、负载和编码器由测试夹具模拟。曲线用于核对数据路径，实际电机方向、动态响应和保护动作仍待现场确认。

## 控制页

按操作卡完成实验准备。选择模式并点击「应用模式与给定」，核对已选模式及给定。[驱动使能](enable.png) 后应显示「驱动已使能，PWM 未输出」，仍须手动启动。运行中改数值后点「更新给定」。更新前显示草稿，收到对应控制拍的采用版本和值后再显示已采用。退出本模式保留继电器，清空草稿，等待下一次操作。正常停止会释放继电器。紧急情况用顶栏 STOP 并独立核实断能。

| 实验 | 截图与核对结果 |
| --- | --- |
| [电压开环](voltage.png) | 未对齐，固定试验角。分别给 `ud_ref` +0.125 V、`uq_ref` −0.25 V，再给 −0.5/+0.25 V 和 −0.3 rad，最后两轴归零。用 `ud`、`uq`、`id`、`iq`、实测及控制采用的 Udc 核对。电压为指令值。 |
| [电流闭环](current.png) | 先用固定角给 +0.14/−0.08 Apeak，再从右栏更新至 −0.23/+0.18 Apeak。核对电流参考、反馈和限幅前后电压。归零退出。对齐后再次手动进入，角度改用 QEP。 |
| [初始对齐](alignment.png) | 单独启动，观察电流和速度。确认对齐完成后回到待运行，PWM 和驱动关，继电器保持。未自动进入运动。 |
| [速度闭环](speed.png) | 目标 +5、−12.375、0 mm/s。核对目标、斜坡后 `v_ref`、`v` 及 `iq_ref`、`iq`。此段 QEP 保持静止。 |
| [位置闭环](position.png) | `x_ref` 相对本轮确认的行程零点。模拟编码器移动至 +0.25 mm 后启动。只改 `id_ref` 时仍保持 +0.25 mm（采样号 93253500）。随后给 +4.5 mm，由夹具独立推进 QEP，实际到位后再给 −3.125 mm。核对轨迹、位置误差、位置环限速后的 `v_ref_pos` 和斜坡后 `v_ref`。 |

[窄窗 990 × 570](narrow.png) 与 [模拟拒绝](rejected.png) 使用隔离的 Qt 协议替身。测试在刷新间隙分别从左右输入，覆盖负号、小数、零、上下界、失焦及恢复布局。拒绝后不确认、不重发。另见 [运行中越界](invalid.png)，电流草稿 −1.20001 Apeak 被本地拦截，控制器仍采用 +0.18 Apeak。

## 记录与取证

- [短窗待下载](capture.png) 时 PC 趋势仍采集。暂停显示期间趋势点数继续增长。运行中从 +0.03 更新到 −0.08 Apeak，采用版本 34 在采样号 111872000 触发，末拍为 111999500。正常停止后[下载、导出和重开](history.png)。逐点检查 256 个样本，采样号步长 500，tick 步长 5000，首末相距 25.5 ms。
- [故障现场](fault.png) 为电压开环，模拟 B 相 ADC 原码 11312，零偏 10812，换算 −1.733959 Apeak，越过 1.5 Apeak 门限。STOP 后保留首故障及短窗，独立保存故障 JSON，再下载并[重开短窗](fault-history.png)。触发拍 19132000，首故障拍 19161500，同一拍电流和 tick 一致。60 点提前结束，采集漏帧 0，保护拍缺控制回读 1。最后的橙色离散点是故障拍，保留反馈中断处的断线。

试运行与输入分区参考 [PANATERM for Multi 操作手册第 105 页](https://industry.panasonic.com/ac/cdn/e/motor/fa-motor/ac-servo/manual/panaterm-for-multi_e.pdf#page=105) 和 [TwinCAT 3 Drive Manager 2 试运行](https://infosys.beckhoff.com/content/1033/asi8100_ba/21998921867.html)。同页操作、比较位置和速度偏差、就近开始采集参考 [Manual Scope View](https://infosys.beckhoff.com/content/1033/ax8000_fb/8730262283.html)。

验收入口为 [Flow.test_five_modes 与 Flow.test_voltage_fault_trace](../../../../../tests/test_e42_flow.py)，共用[Qt 操作和波形断言](../../../../../tests/e44_controls.py)。另见 [输入与窄窗](../../../../../tests/test_e42_ui.py) 及 [拒绝、回退与抢占](../../../../../tests/test_e4_studio.py)。原始趋势、短窗和 JSON 留在本机。
